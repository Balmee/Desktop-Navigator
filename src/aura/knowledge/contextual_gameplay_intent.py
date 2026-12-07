"""Experimental contextual classifier. No advice generation or live-state trust."""
import re, json, time
from dataclasses import replace
from .hybrid_gameplay_intent import HybridGameplayIntentClassifier, HybridResult, PROTOTYPES, DEFAULT, temporal, explicit, has, unit

class ContextualGameplayIntentClassifier(HybridGameplayIntentClassifier):
    def classify(self, question, context=None):
        start=time.perf_counter(); t='unknown'; score=gap=None; metrics=[]
        def finish(intent, urgency, path, error=None):
            r=HybridResult((intent,),urgency,path,(time.perf_counter()-start)*1000,t,error,'needs_context' if intent=='clarification' else 'unassessed',score,gap).to_dict()
            r['inference_metrics']=metrics
            return r
        try:
            if not isinstance(question,str) or not question.strip() or len(question)>4000: raise ValueError('Invalid question')
            if context is not None and not isinstance(context,dict): raise ValueError('Invalid context')
            q=question.casefold().replace('’',"'").strip(); t=temporal(q)
            # Separate explicit present-tense clauses from earlier events.
            clauses=re.split(r'[.!?;]+|\bbut\b',q)
            for c in clauses:
                if temporal(c)=='unspecified_or_current' and (explicit(c,temporal(c)) or (has(c,r'\b(one shot|one hit|about to die|nearly dead|dying)\b') and has(c,r'\b(diving|chasing|shooting|attacking|damage|killing)\b'))):
                    return finish('emergency_survival',0,'emergency_rule')
            if re.fullmatch(r'(?:and )?(?:what about|how about) (?:the )?(?:early game|midgame|mid game|late game|endgame|that|it|then)[?.! ]*',q):
                return finish('clarification',4,'followup_rule')
            if has(q,r'\b(what|which)\b[^?]{0,70}\b(buy|purchase|build|item)\b') and not has(q,r'\b(counter\w*|against|antiheal|anti-heal)\b'):
                return finish('build',3,'purchase_rule')
            if has(q,r'\b(how (?:can|do|should) i|can i|should i)\b[^?]{0,55}\b(escape|retreat|disengage|get out|get away)\b'):
                return finish('disengagement',4 if t=='hypothetical' or has(q,r'\b(future|in general)\b') else 1,'tactical_rule')
            if t=='unspecified_or_current' and has(q,r'\bshould i (?:fight|engage|attack)\b') and not has(q,r'\b(boss|walker|guardian|patron|objective)\b'):
                return finish('engagement',1,'tactical_rule')
            allowed=[k for k in PROTOTYPES if k!='emergency_survival']+['unknown']
            if self.vectors is None: self.prepare()
            st=time.perf_counter(); response=self._client().embed(model=self.embedding_model,input=['search_query: '+question]); metrics.append(self.metric(response,st,'embedding'))
            if len(response.embeddings)!=1: raise ValueError('Embedding count mismatch')
            v=unit(response.embeddings[0]); scores={}
            for k,w in self.vectors:
                if k not in allowed: continue
                if len(v)!=len(w): raise ValueError('Embedding dimension mismatch')
                scores[k]=max(scores.get(k,-1),sum(a*b for a,b in zip(v,w)))
            ranked=sorted(scores,key=scores.get,reverse=True); intent=ranked[0]; score=scores[intent]; gap=score-scores[ranked[1]]
            if score<self.threshold or gap<self.margin:
                schema={'type':'object','required':['intent'],'additionalProperties':False,'properties':{'intent':{'type':'string','enum':allowed}}}
                st=time.perf_counter(); response=self._client().chat(model=self.model,messages=[{'role':'system','content':'Classify Valve Deadlock intent, not advice. Missing details do not imply clarification. Counter-build requires a specific counter target or mechanic. Hypothetical escape is disengagement. Select one label. '+json.dumps(PROTOTYPES)},{'role':'user','content':json.dumps({'question':question,'temporal_hint':t,'candidates':ranked[:3]})}],format=schema,stream=False,options={'temperature':0,'num_predict':64,'num_ctx':4096}); metrics.append(self.metric(response,st,'llm'))
                if getattr(response,'done_reason',None)=='length': raise ValueError('Truncated classification')
                obj=json.loads(response.message.content)
                if not isinstance(obj,dict) or set(obj)!={'intent'} or obj['intent'] not in allowed: raise ValueError('Invalid intent')
                intent=obj['intent']; path='llm_disambiguation'
            else: path='semantic'
            if intent=='unknown': return finish(intent,None,path,'Unresolved intent')
            return finish(intent,4 if t=='hypothetical' else DEFAULT[intent],path)
        except Exception as exc: return finish('unknown',None,'failure',str(exc))
    @staticmethod
    def metric(response,start,stage):
        return {'stage':stage,'wall_ms':(time.perf_counter()-start)*1000,**{k:getattr(response,k,None) for k in ('total_duration','load_duration','prompt_eval_count','eval_count')}}
