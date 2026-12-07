"""Independent experimental router; no advice or gameplay actions."""
import re, math, json, time
from dataclasses import dataclass, asdict
from .gameplay_intent import INTENTS, WORDS

PROTOTYPES = {
'emergency_survival': ('I am dying under enemy attack','critical health and enemies pursuing me'),
'disengagement': ('escape pursuit and retreat from combat','how to get away from enemies'),
'engagement': ('decide whether to fight an enemy now','should I attack this opponent'),
'lane_recovery': ('recover from losing lane','opponent dominates my lane'),
'economy': ('collect souls farm waves and neutral camps','increase farming efficiency'),
'rotation': ('leave lane and rotate to another lane','when to roam or switch lanes'),
'build': ('which items should I purchase for my hero','choose my next upgrade'),
'counter_build': ('buy items to counter enemy healing or damage','itemize against an opponent'),
'objective_commitment': ('attempt Mid Boss or take an objective','should our team start the boss'),
'objective_contest': ('contest enemy objective or steal Rejuvenator','opponents are taking boss should we interfere'),
'teamfight': ('position and coordinate during team fights','where to stand in group combat'),
'endgame': ('finish match destroy Patron and enemy base','close out a winning game'),
'mechanical_information': ('explain how a hero ability or item works','what does this mechanic mean'),
'clarification': ('what about that without a previous topic','ambiguous follow up'),
'out_of_domain': ('cooking travel geography unrelated to video games','general non gaming question')}
DEFAULT = dict(zip(INTENTS, (0,1,1,2,3,2,3,3,2,2,2,2,4,4,4,None)))
@dataclass(frozen=True)
class HybridResult:
    intents: tuple
    urgency: int | None
    pathway: str
    processing_ms: float
    temporal: str
    error: str | None = None
    information_sufficiency: str = 'unassessed'
    similarity: float | None = None
    margin: float | None = None
    @property
    def maximum_words(self): return WORDS[self.urgency] if self.urgency is not None else None
    def to_dict(self): return {**asdict(self),'maximum_words':self.maximum_words}

def has(q,p): return bool(re.search(p,q))
def temporal(q):
    if has(q,r'\b(if i were|hypothetically|suppose|what if|if i had)\b'): return 'hypothetical'
    if has(q,r"\b(not|never|no longer|isn't|aren't|wasn't|don't)\b[^.!?;]{0,45}\b(chas\w*|dying|attack\w*|danger|dead|low health)\b"): return 'negated'
    if has(q,r'\b(last fight|earlier|previously|yesterday|last match|i was|i had)\b'): return 'historical'
    return 'unspecified_or_current'
def explicit(q,t):
    if t=='unspecified_or_current' and has(q,r'\b(nearly dead|about to die|almost dead|dying|one hit from death|critical health|one hp)\b') and has(q,r'\b(chas\w*|attack\w*|shoot\w*|pursu\w*|damage|under fire|enemy|enemies)\b'): return 'emergency_survival'
    return None

def unit(v):
    if not v or any(not math.isfinite(x) for x in v): raise ValueError('Invalid embedding')
    n=math.sqrt(sum(x*x for x in v))
    if not n: raise ValueError('Zero embedding')
    return [x/n for x in v]
class HybridGameplayIntentClassifier:
    def __init__(self,client=None,embedding_model='nomic-embed-text',model='qwen3-vl:8b-instruct',threshold=.55,margin=.08):
        self.client=client; self.embedding_model=embedding_model; self.model=model; self.threshold=threshold; self.margin=margin; self.vectors=None
    def _client(self):
        if self.client is None:
            from ollama import Client
            self.client=Client(host='http://127.0.0.1:11434',timeout=10,trust_env=False,follow_redirects=False)
        return self.client
    def embed(self,texts):
        vs=self._client().embed(model=self.embedding_model,input=texts).embeddings
        if len(vs)!=len(texts): raise ValueError('Embedding count mismatch')
        vs=[unit(v) for v in vs]
        if len({len(v) for v in vs})!=1: raise ValueError('Embedding dimension mismatch')
        return vs
    def prepare(self):
        labels=[k for k,ps in PROTOTYPES.items() for _ in ps]
        vectors=self.embed(['search_document: '+p for ps in PROTOTYPES.values() for p in ps])
        self.vectors=list(zip(labels,vectors))
    def classify(self,question,context=None):
        start=time.perf_counter(); t='unknown'; score=gap=None
        def result(intent,urgency,path,error=None):
            return HybridResult((intent,),urgency,path,(time.perf_counter()-start)*1000,t,error,'unassessed',score,gap)
        try:
            if not isinstance(question,str) or not question.strip() or len(question)>4000: raise ValueError('Invalid question')
            if context is not None and not isinstance(context,dict): raise ValueError('Invalid context')
            q=question.casefold().replace('’',"'"); t=temporal(q)
            if explicit(q,t): return result('emergency_survival',0,'emergency_rule')
            if self.vectors is None: self.prepare()
            v=self.embed(['search_query: '+question])[0]; scores={}
            for k,w in self.vectors:
                if len(v)!=len(w): raise ValueError('Embedding dimension mismatch')
                s=sum(a*b for a,b in zip(v,w)); scores[k]=max(scores.get(k,-1),s)
            ranked=sorted(scores,key=scores.get,reverse=True); intent=ranked[0]; score=scores[intent]; gap=score-scores[ranked[1]]
            # Emergency cannot be inferred from similarity alone. Context is not yet trusted.
            if score<self.threshold or gap<self.margin or intent=='emergency_survival':
                schema={'type':'object','required':['intent'],'additionalProperties':False,'properties':{'intent':{'type':'string','enum':list(INTENTS)}}}
                prompt='Classify Deadlock player intent, not advice. Missing hero details do not mean clarification. Clarification only for unresolved references. Choose one label. Definitions: '+json.dumps(PROTOTYPES)
                response=self._client().chat(model=self.model,messages=[{'role':'system','content':prompt},{'role':'user','content':json.dumps({'question':question,'temporal_hint':t,'semantic_candidates':ranked[:3]})}],format=schema,stream=False,options={'temperature':0,'num_predict':64,'num_ctx':4096})
                if getattr(response,'done_reason',None)=='length': raise ValueError('Truncated classification')
                obj=json.loads(response.message.content)
                if not isinstance(obj,dict) or set(obj)!={'intent'} or obj['intent'] not in INTENTS: raise ValueError('Invalid intent')
                intent=obj['intent']; path='llm_disambiguation'
            else: path='semantic'
            if intent=='emergency_survival': return result('unknown',None,path,'Emergency requires corroboration')
            urgency=DEFAULT[intent]
            if t=='hypothetical' and intent not in ('unknown','out_of_domain'): urgency=4
            return result(intent,urgency,path)
        except Exception as exc: return result('unknown',None,'failure',str(exc))
