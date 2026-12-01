"""Read-only entity grounding, compact evidence and local semantic search."""
import hashlib
import html
import json
import math
import re
from pathlib import Path
from aura.knowledge.retrieval import KnowledgeEvidence, RetrievalResult
import time


def clean(value):
    value = re.sub(r'<svg\b[^>]*>.*?</svg\s*>', ' ', str(value), flags=re.I|re.S)
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', value)).split())


def compact_record(data):
    result = {k:data[k] for k in ('id','name','type','cost','item_tier','item_slot_type','ability_type','hero_type') if k in data}
    desc = data.get('description', {})
    if isinstance(desc, dict):
        result['description'] = {k:clean(v) for k,v in desc.items() if isinstance(v,str) and k != 'lore'}
    elif isinstance(desc,str):
        result['description'] = clean(desc)
    props = data.get('properties') or {}
    sections = data.get('tooltip_sections') or []
    keys = set()
    texts = []
    def walk(obj):
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k in ('properties','elevated_properties','important_properties') and isinstance(v,list):
                    keys.update(x for x in v if isinstance(x,str))
                elif k == 'loc_string' and isinstance(v,str):
                    texts.append(clean(v))
                else: walk(v)
        elif isinstance(obj,list):
            for v in obj: walk(v)
    walk(sections)
    walk(data.get('tooltip_details') or {})
    if texts: result['tooltip_text'] = list(dict.fromkeys(texts))
    if isinstance(props,dict):
        result['properties'] = {k:{f:clean(v[f]) for f in ('value','label','postfix','prefix') if f in v and isinstance(v[f],(str,int,float))} for k,v in props.items() if isinstance(v,dict) and (k in keys or (not keys and str(v.get('value','0')) not in ('0','','None')))}
    return result


def compact_evidence(e):
    d=e.data
    if e.entity_type == 'popular_item':
        data={k:d.get(k) for k in ('hero_id','phase','pick_pct','winrate_pct','statistics_timestamp')}
        data['item']=compact_record(d['item'])
    elif e.entity_type=='ability' and 'ability' in d:
        data={'hero_id':d['hero_id'],'slot':d['slot'],'ability':compact_record(d['ability'])}
    else: data=compact_record(d)
    return {'evidence_id':e.evidence_id,'entity_type':e.entity_type,'name':e.name,'data':data,'patch_verified':False}


class EntityGrounder:
    def __init__(self,retriever):
        with retriever._connect() as c:
            rows=c.execute("SELECT id,name,'hero' AS kind FROM heroes UNION ALL SELECT id,name,CASE WHEN type='ability' THEN 'ability' ELSE 'item' END FROM items WHERE type='ability' OR shop_eligible=1").fetchall()
        self.entries=[dict(r) for r in rows if r['name']]
    def match(self,question):
        matches=[]
        for e in self.entries:
            pattern=r'(?<!\w)'+re.escape(e['name'])+r'(?!\w)'
            if re.search(pattern,question,re.I): matches.append(e)
        return sorted(matches,key=lambda e:(-len(e['name']),e['kind'],e['id']))[:40]


def unit(vector):
    norm=math.sqrt(sum(float(x)**2 for x in vector))
    if not math.isfinite(norm) or norm==0: raise ValueError('Invalid embedding')
    return [float(x)/norm for x in vector]


class SemanticItemSearch:
    def __init__(self,retriever,client,cache='data/knowledge/semantic_items.json',model='nomic-embed-text'):
        self.retriever=retriever; self.client=client; self.model=model
        with retriever._connect() as c:
            self.rows=[dict(r) for r in c.execute('SELECT id,name,class_name,cost,raw_json FROM items WHERE shop_eligible=1 ORDER BY id')]
        docs=['search_document: '+json.dumps(compact_record(json.loads(r['raw_json'])),ensure_ascii=False) for r in self.rows]
        key=hashlib.sha256(json.dumps([model,docs],ensure_ascii=False).encode()).hexdigest()
        path=Path(cache); vectors=None
        if path.exists():
            try:
                saved=json.loads(path.read_text(encoding='utf-8'))
                if saved['key']==key: vectors=[unit(v) for v in saved['vectors']]
                if vectors is not None and (len(vectors)!=len(docs) or len({len(v) for v in vectors})!=1): vectors=None
            except (ValueError,KeyError,TypeError): vectors=None
        if vectors is None:
            vectors=[]
            for i in range(0,len(docs),16):
                response=client.embed(model=model,input=docs[i:i+16],truncate=False)
                vectors.extend(unit(v) for v in response['embeddings'])
            if len(vectors)!=len(docs) or len({len(v) for v in vectors})!=1: raise ValueError('Embedding count or dimension mismatch')
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix('.tmp'); temp.write_text(json.dumps({'key':key,'vectors':vectors}),encoding='utf-8'); temp.replace(path)
        self.vectors=vectors
    def search(self,query,maximum_cost=None,limit=10):
        started=time.perf_counter()
        q=unit(self.client.embed(model=self.model,input='search_query: '+query,truncate=False)['embeddings'][0])
        ranked=[]
        for row,v in zip(self.rows,self.vectors):
            if len(q)!=len(v): raise ValueError('Embedding dimension mismatch')
            if maximum_cost is not None and (row['cost'] is None or row['cost']>maximum_cost): continue
            score=sum(a*b for a,b in zip(q,v))
            ranked.append((score,row))
        ranked.sort(key=lambda x:(-x[0],x[1]['id']))
        evidence=tuple(self.retriever._evidence(r,'item',s,'semantic_similarity') for s,r in ranked[:limit])
        return RetrievalResult(query,evidence,(time.perf_counter()-started)*1000,('Semantic similarity is not proof of suitability; patch unverified.',))
