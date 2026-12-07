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
client=Client(host='http://127.0.0.1:11434',timeout=30,trust_env=False,follow_redirects=False)
db='data/knowledge/deadlock.sqlite3'
router=GroundedRouter(ContextualGameplayIntentClassifier(client=client),EntityResolver(db),KnowledgeRetriever(db),StrategyRetriever('data/knowledge/strategy/reviewed/corpus.json',client=client))
results=[]
for q in ['What should I buy on Infernus?','Should we contest Mid Boss or keep farming?','How should I farm efficiently?','Explain Afterburn','I am nearly dead and enemies are chasing me','What about midgame?','How do I bake a cake?']:
 now=time.monotonic(); facts=(ContextFact('player_hero','Infernus',Source.USER,now,'demo',1,'hero'),ContextFact('net_worth',12000,Source.USER,now,'demo',1,'wealth'))
 start=time.perf_counter(); r=router.route(q,ContextSnapshot('demo',1,now,facts)); results.append({'question':q,'elapsed_ms':(time.perf_counter()-start)*1000,**r}); print(q,r['intents'],r['disposition'],r['missing'])
p=Path('data/validation/grounded_router')/datetime.now().strftime('%Y%m%d_%H%M%S'); p.mkdir(parents=True,exist_ok=True); (p/'report.json').write_text(json.dumps(results,indent=2),encoding='utf-8'); print(p/'report.json')
