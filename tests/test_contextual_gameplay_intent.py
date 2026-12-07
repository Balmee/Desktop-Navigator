from test_hybrid_gameplay_intent import Fake,unittest
from aura.knowledge.contextual_gameplay_intent import ContextualGameplayIntentClassifier
from run_contextual_gameplay_intent import CASES,EXTRA
class Tests(unittest.TestCase):
    def check(self,q,i,u):
        r=ContextualGameplayIntentClassifier(Fake()).classify(q); self.assertEqual((r['intents'][0],r['urgency']),(i,u))
    def test_followup(self): self.check('What about midgame?','clarification',4)
    def test_escape(self): self.check('How can I escape these enemies chasing me?','disengagement',1)
    def test_hypothetical(self): self.check('If I were nearly dead, how should I escape?','disengagement',4)
    def test_purchase(self): self.check('I was almost killed last fight. What should I buy?','build',3)
    def test_mixed(self): self.check('I was safe earlier but now I am nearly dead and enemies are chasing me','emergency_survival',0)
    def test_negated(self): self.check('I am not being chased. How do I farm?','economy',3)
    def test_count(self): self.assertEqual(len(CASES+EXTRA),60)
    def test_invalid(self): self.assertIsNone(ContextualGameplayIntentClassifier().classify('')['urgency'])
if __name__=='__main__': unittest.main()
