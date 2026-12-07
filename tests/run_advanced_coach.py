import sys,json,time
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from ollama import Client
from aura.knowledge.context_evidence import ContextFact,ContextSnapshot,Source
from aura.knowledge.entity_grounding import EntityResolver
from aura.knowledge.contextual_gameplay_intent import ContextualGameplayIntentClassifier
from aura.knowledge.retrieval import KnowledgeRetriever
from aura.knowledge.strategy_retrieval import StrategyRetriever
from aura.knowledge.grounded_router import GroundedRouter
from aura.knowledge.mechanics_ranker import MechanicsRanker
from aura.knowledge.advanced_coach import AdvancedCoach

def create_coach():
    client=Client(host='http://127.0.0.1:11434',timeout=60,trust_env=False,follow_redirects=False)
    db='data/knowledge/deadlock.sqlite3'; retriever=KnowledgeRetriever(db)
    router=GroundedRouter(ContextualGameplayIntentClassifier(client=client),EntityResolver(db),retriever,StrategyRetriever('data/knowledge/strategy/reviewed/corpus.json',client=client))
    return AdvancedCoach(router,MechanicsRanker(retriever),client)

def snapshot(values):
    now=time.monotonic(); return ContextSnapshot('demo',1,now,tuple(ContextFact(k,v,Source.USER,now,'demo',1,k) for k,v in values.items()))

def main():
    coach=create_coach(); rows=[]
    cases=[('What should I buy on Infernus?',{'player_hero':'Infernus','available_souls':1600,'owned_items':()}),('What should I buy to reduce enemy healing against Abrams?',{'player_hero':'Infernus','opponent_heroes':('Abrams',),'available_souls':1600,'owned_items':()}),('What should I buy on Infernus?',{'player_hero':'Infernus','available_souls':0}),('What should I buy on Infernus?',{'player_hero':'Infernus','net_worth':12000}),('Explain Afterburn',{}),('How do I recover after losing my lane?',{}),('Should we contest Mid Boss or keep farming?',{}),('I am nearly dead and two enemies are chasing me',{'health_fraction':.12}),('How should I farm efficiently?',{}),('How do I bake a cake?',{})]
    for q,values in cases:
        r=coach.ask(q,snapshot(values)); rows.append(dict(question=q,input_context=values,**r)); print(q,'\n',r.get('text') or r.get('error'),'\n',round(r['total_ms'],1),'ms\n')
    p=Path('data/validation/advanced_coach')/datetime.now().strftime('%Y%m%d_%H%M%S'); p.mkdir(parents=True,exist_ok=True); (p/'report.json').write_text(json.dumps(rows,indent=2),encoding='utf-8'); print(p/'report.json')
if __name__=='__main__': main()
