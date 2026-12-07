"""Bounded session memory and asynchronous, latest-request-wins reasoning."""
import re, time, uuid, threading
from collections import deque
from aura.knowledge.context_evidence import ContextFact, ContextSnapshot, Source

class Conversation:
    def __init__(self, coach, hero=None):
        self.coach=coach; self.session=uuid.uuid4().hex; self.facts={}; self.history=deque(maxlen=6)
        if hero: self.set_fact('player_hero',hero)
    def set_fact(self,k,v):
        f=ContextFact(k,v,Source.USER,time.monotonic(),self.session,1,uuid.uuid4().hex)
        self.facts[k]=f
    def prepare(self,text):
        # Explicit, narrow speech aliases; only use identities in local catalogue.
        for alias,name in [('in furnace','Infernus'),('infer nus','Infernus'),('heal bane','Healbane'),('midboss','Mid Boss'),('after burn','Afterburn')]:
            if any(e.name==name for rows in self.coach.router.resolver.rows.values() for e,_ in rows):
                text=re.sub(r'\b'+alias+r'\b',name,text,flags=re.I)
        return text
    def ask(self,text):
        text=self.prepare(text); q=text
        hero=re.search(r"\b(?:I am playing|I'm playing|my hero is)\s+([^.!?]+)",text,re.I)
        if hero:
            r=self.coach.router.resolver.resolve(hero[1].strip(),'hero')
            if r.entity: self.set_fact('player_hero',r.entity.name)
        budget=re.search(r"\b(?:I have|I've got|I can spend)\s+([\d,]+)\s+(?:available\s+)?souls\b",text,re.I)
        if budget: self.set_fact('available_souls',int(budget[1].replace(',','')))
        if self.history and re.match(r'^(?:what (?:about|if)|and\b|why\b|what should I buy after that)',text,re.I):
            prev=self.history[-1]; q=prev['question']+'; follow-up: '+text
            if prev['items']: q+='; previously suggested (not confirmed owned): '+', '.join(prev['items'])
        snap=ContextSnapshot(self.session,1,time.monotonic(),tuple(self.facts.values()))
        result=self.coach.ask(q,snap)
        return dict(result,transcript=text,resolved_question=q)
    def commit(self,result):
        if result.get('success') and result.get('text'):
            self.history.append({'question':result['transcript'],'answer':result['text'],'items':[r['name'] for r in result.get('recommendations',[])]})

class LatestWorker:
    def __init__(self,conversation,deliver):
        self.conversation=conversation; self.deliver=deliver; self.cv=threading.Condition(); self.pending=None; self.generation=0; self.closed=False
        self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def submit(self,text):
        with self.cv:
            if self.closed: return
            self.generation+=1; self.pending=(self.generation,text); self.cv.notify()
    def run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.pending is not None)
                if self.closed:return
                gen,text=self.pending; self.pending=None
            try: result=self.conversation.ask(text)
            except Exception as e: result={'success':False,'error':str(e)}
            with self.cv:
                if self.closed or gen!=self.generation: continue
                self.conversation.commit(result); self.deliver(result)
    def close(self):
        with self.cv:self.closed=True; self.pending=None; self.cv.notify_all()
        self.thread.join(timeout=2)
