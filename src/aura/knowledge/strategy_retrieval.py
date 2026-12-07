"""Read-only hybrid retrieval over explicitly reviewed qualitative claims."""
import json, re, math, time, hashlib, os, tempfile
from pathlib import Path
from collections import Counter

def tokens(text):
    return re.findall(r'[a-z0-9]+', text.lower().replace('midboss','mid boss'))

STOP=set('a an the i my me is are to of in on for and or what how should do can when with it'.split())
def words(text):
    return { {"farming":"farm", "farmed":"farm", "farms":"farm", "lanes":"lane", "waves":"wave", "camps":"camp"}.get(w,w) for w in tokens(text) }-STOP

class StrategyRetriever:
    def __init__(self, path, client=None, model='nomic-embed-text', *, cache_path=None, model_identity=None):
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        if data['schema_version']!=2: raise ValueError('Unsupported corpus schema')
        self.rows=[]; seen=set(); self.client=client; self.model=model; self.vectors=None
        for r in data['records']:
            if r['review_status']!='approved' or r['patch_verified'] is not False or r['numerical_claim'] is not False: continue
            if r['id'] in seen: raise ValueError('Duplicate identifier')
            seen.add(r['id'])
            self.rows.append({k:r[k] for k in ('id','subject','category','kind','text','conditions','source_url','source_sha256','original_fingerprint','patch_verified','patch_sensitive','review_scope')})
        if not self.rows: raise ValueError('Empty eligible corpus')
        self.cache_path=Path(cache_path) if cache_path else None
        self.model_identity=model_identity
        self.cache_status="disabled"
        self.inference_metrics=[]
        self.docs=[words(r['subject']+' '+r['text']) for r in self.rows]
        self.df=Counter(w for doc in self.docs for w in doc)
    def _embed(self, texts):
        start=time.perf_counter()
        result=self.client.embed(model=self.model,input=texts)
        self.inference_metrics.append(dict(count=len(texts),wall_ms=(time.perf_counter()-start)*1000, **{k: getattr(result,k,None) for k in ("total_duration","load_duration","prompt_eval_count")}))
        vectors=result.embeddings
        if len(vectors)!=len(texts): raise ValueError('Embedding count mismatch')
        out=[]
        for v in vectors:
            norm=math.sqrt(sum(x*x for x in v))
            if not norm or not math.isfinite(norm): raise ValueError('Invalid embedding')
            out.append([x/norm for x in v])
        if len({len(v) for v in out})!=1: raise ValueError('Embedding dimensions mismatch')
        return out
    def prepare(self):
        if self.client is None: raise ValueError('No embedding client')
        docs=['search_document: '+r['subject']+' '+r['text'] for r in self.rows]
        key=hashlib.sha256(json.dumps([2,self.model,self.model_identity,self.rows],sort_keys=True).encode()).hexdigest()
        enabled=self.cache_path is not None and bool(self.model_identity)
        if enabled:
            try:
                cached=json.loads(self.cache_path.read_text(encoding='utf-8'))
                v=cached['vectors']
                if cached['key']!=key or len(v)!=len(docs) or not v[0] or len({len(x) for x in v})!=1 or any(not math.isfinite(y) for x in v for y in x) or any(abs(sum(y*y for y in x)-1)>1e-4 for x in v): raise ValueError('Invalid cache')
                self.vectors=v; self.cache_status='hit'; return
            except (OSError,ValueError,KeyError,TypeError,IndexError): self.cache_status='miss'
        vectors=[]
        for i in range(0,len(docs),16): vectors.extend(self._embed(docs[i:i+16]))
        if len({len(v) for v in vectors})!=1: raise ValueError('Batch dimension mismatch')
        self.vectors=vectors
        if enabled:
            self.cache_path.parent.mkdir(parents=True,exist_ok=True)
            tmp=None
            try:
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.cache_path.parent,delete=False) as f:
                    tmp=f.name; json.dump(dict(key=key,vectors=vectors),f)
                os.replace(tmp,self.cache_path); self.cache_status='written'
            except OSError: self.cache_status='write_failed'
            finally:
                if tmp and os.path.exists(tmp): os.unlink(tmp)
    def warmup(self):
        return self._embed(['search_query: Deadlock gameplay'])
    def search(self, query, *, categories=(), limit=5, semantic=True):
        if not isinstance(query,str) or not query.strip() or len(query)>4000: raise ValueError('Invalid query')
        if not 1<=limit<=20: raise ValueError('Invalid limit')
        start=time.perf_counter(); metric_start=len(self.inference_metrics); q=words(query); warnings=[]; similarities=None
        if semantic:
            try:
                if self.vectors is None: self.prepare()
                v=self._embed(['search_query: '+query])[0]
                if len(v)!=len(self.vectors[0]): raise ValueError('Embedding dimensions mismatch')
                similarities=[sum(a*b for a,b in zip(v,d)) for d in self.vectors]
            except Exception as e: warnings.append('Semantic unavailable: '+str(e))
        ranking_start=time.perf_counter()
        weight=lambda w: math.log(1+len(self.rows)/(1+self.df[w]))
        denom=sum(weight(w) for w in q) or 1
        ranked=[]
        for i,r in enumerate(self.rows):
            lex=sum(weight(w) for w in q & self.docs[i])/denom
            subject=' '.join(tokens(r['subject'])); exact=bool(subject and (' '+subject+' ') in (' '+' '.join(tokens(query))+' '))
            sim=similarities[i] if similarities is not None else None
            if not lex and not exact and (sim is None or sim<.45): continue
            score=(.45*lex+.55*max(0,sim) if sim is not None else lex)+.15*exact+.08*(r['category'] in categories)
            if sim is not None and score < .30: continue
            if "before the match begins" in r["text"].lower() and any(w in q for w in ("losing","lost","currently")): score-=.20
            ranked.append(dict(r,score=score,lexical_score=lex,semantic_score=sim,subject_match=exact))
        ranked.sort(key=lambda r:(-r['score'],r['id']))
        return dict(query=query,mode='hybrid' if similarities is not None else 'lexical',records=ranked[:limit],warnings=warnings,processing_ms=(time.perf_counter()-start)*1000,patch_verified=False,ranking_ms=(time.perf_counter()-ranking_start)*1000,inference_metrics=self.inference_metrics[metric_start:])
