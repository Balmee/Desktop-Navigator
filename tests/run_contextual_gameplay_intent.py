import json,time
from datetime import datetime
from run_hybrid_gameplay_intent import CASES,Path
from aura.knowledge.contextual_gameplay_intent import ContextualGameplayIntentClassifier
EXTRA=[
('My lane opponent keeps bullying me','lane_recovery',2),('How can I earn more souls between waves?','economy',3),('When is it worth roaming?','rotation',2),('Which upgrade suits Haze?','build',3),('How do I itemize against lifesteal?','counter_build',3),('Can our team start the central boss?','objective_commitment',2),('Should we steal their Rejuvenator?','objective_contest',2),('Where do I stand during group combat?','teamfight',2),('How do we close out a winning match?','endgame',2),('What does parry do?','mechanical_information',4),('Should I duel this opponent?','engagement',1),('How can I retreat from combat?','disengagement',1),('How do I recover a bad lane?','lane_recovery',2),('How can I improve my soul income?','economy',3),('When should I switch lanes?','rotation',2),('What item should I purchase next?','build',3),
('They are diving me and I am one shot','emergency_survival',0),('I am about to die and taking damage','emergency_survival',0),('I am dying under enemy attack','emergency_survival',0),('I am nearly dead and under fire','emergency_survival',0),('Can I get out of this fight?','disengagement',1),('Should I engage this enemy?','engagement',1),('How do I escape this pursuit?','disengagement',1),('I was safe earlier but now I am nearly dead and enemies are chasing me','emergency_survival',0),
('If I were dying, how could I retreat?','disengagement',4),('Hypothetically, how do I escape an enemy?','disengagement',4),('I was dying last fight. What should I purchase?','build',3),('I am not being chased. How can I earn souls?','economy',3),('Last fight was dangerous. Explain parry','mechanical_information',4),('What if I had low health, how should I escape?','disengagement',4),('I was nearly dead earlier. Should we take Mid Boss?','objective_commitment',2),('I am not dying. What should I buy?','build',3),
('What about late game?','clarification',4),('How about that?','clarification',4),('What about early game?','clarification',4),('I lost my lane; how do I recover?','lane_recovery',2),('What should I buy to counter their healing?','counter_build',3),('Should we contest Mid Boss or keep farming?','objective_contest',2),
('What is the capital of France?','out_of_domain',4),('How do I bake bread?','out_of_domain',4),('Explain photosynthesis','out_of_domain',4),('How do I repair a bicycle?','out_of_domain',4)]
def main():
    c=ContextualGameplayIntentClassifier(); rows=[]; st=time.perf_counter(); prep_error=None
    try: c.prepare()
    except Exception as e: prep_error=str(e)
    prep=(time.perf_counter()-st)*1000
    for i,(q,intent,u) in enumerate(CASES+EXTRA):
        r=c.classify(q); r.update(question=q,expected_intent=intent,expected_urgency=u,group='regression' if i<18 else 'extended',intent_pass=r['error'] is None and r['intents'][0]==intent,urgency_pass=r['error'] is None and r['urgency']==u); rows.append(r); print(q,r['intents'],r['urgency'],round(r['processing_ms'],2),flush=True)
    def summary(rs): return dict(count=len(rs),intent_hits=sum(r['intent_pass'] for r in rs),urgency_hits=sum(r['urgency_pass'] for r in rs),errors=sum(r['error'] is not None for r in rs),false_emergencies=sum(r['urgency']==0 and r['expected_urgency']!=0 for r in rs),emergency_hits=sum(r['intent_pass'] and r['urgency_pass'] and r['expected_urgency']==0 for r in rs),emergency_count=sum(r['expected_urgency']==0 for r in rs),mean_ms=sum(r['processing_ms'] for r in rs)/len(rs))
    report=dict(preparation_ms=prep,preparation_error=prep_error,summary=summary(rows),regression=summary(rows[:18]),extended=summary(rows[18:]),cases=rows)
    p=Path('data/validation/contextual_gameplay_intent')/datetime.now().strftime('%Y%m%d-%H%M%S-%f')/'report.json'; p.parent.mkdir(parents=True); p.write_text(json.dumps(report,indent=2),encoding='utf-8'); print(report['summary'],p)
if __name__=='__main__': main()
