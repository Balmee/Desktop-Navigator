import sys,json
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.hybrid_gameplay_intent import HybridGameplayIntentClassifier
CASES=[('I am nearly dead and two enemies are chasing me','emergency_survival',0),('Should I fight this enemy right now?','engagement',1),('How can I escape these enemies chasing me?','disengagement',1),('I am losing my lane','lane_recovery',2),('How should I farm efficiently?','economy',3),('Should I leave my lane now?','rotation',2),('What should I buy on Infernus?','build',3),('What item counters Abrams healing?','counter_build',3),('Should we take Mid Boss?','objective_commitment',2),('Enemies are taking Mid Boss; should we contest?','objective_contest',2),('Where should I position in a teamfight?','teamfight',2),('How should we finish the game?','endgame',2),('Explain how Afterburn works','mechanical_information',4),('What about midgame?','clarification',4),('How do I bake a cake?','out_of_domain',4),('If I were nearly dead, how should I escape?','disengagement',4),('I was almost killed last fight. What should I buy?','build',3),('I am not being chased. How do I farm?','economy',3)]
def main():
    classifier=HybridGameplayIntentClassifier(); rows=[]
    import time
    start=time.perf_counter(); classifier.prepare(); preparation_ms=(time.perf_counter()-start)*1000
    for question,intent,urgency in CASES:
        result=classifier.classify(question); r=result.to_dict(); r.update(question=question,expected_intent=intent,expected_urgency=urgency,intent_pass=result.error is None and result.intents[0]==intent,urgency_pass=result.error is None and result.urgency==urgency); rows.append(r); print(question, result.intents,result.urgency,round(result.processing_ms,2),flush=True)
    summary={'preparation_ms':preparation_ms,'count':len(rows),'intent_hits':sum(r['intent_pass'] for r in rows),'urgency_hits':sum(r['urgency_pass'] for r in rows),'errors':sum(r['error'] is not None for r in rows),'mean_ms':sum(r['processing_ms'] for r in rows)/len(rows)}
    path=Path('data/validation/hybrid_gameplay_intent')/datetime.now().strftime('%Y%m%d_%H%M%S_%f')/'report.json'; path.parent.mkdir(parents=True); path.write_text(json.dumps({'summary':summary,'cases':rows},indent=2),encoding='utf-8'); print(summary,path)
if __name__=='__main__': main()
