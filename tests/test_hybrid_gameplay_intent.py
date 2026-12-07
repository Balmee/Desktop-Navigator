import sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.hybrid_gameplay_intent import *
class Fake:
    def embed(self,**kw): return NS(embeddings=[[1.,0.] for _ in kw['input']])
    def chat(self,**kw): return NS(message=NS(content='{"intent":"economy"}'))
class Tests(unittest.TestCase):
    def test_emergency(self): self.assertEqual(HybridGameplayIntentClassifier().classify('I am nearly dead and enemies are chasing me').urgency,0)
    def test_negated(self): self.assertIsNone(explicit('i am not being chased and nearly dead', 'negated'))
    def test_historical(self): self.assertEqual(temporal('i was nearly dead last fight'),'historical')
    def test_hypothetical(self): self.assertEqual(temporal('if i were nearly dead'),'hypothetical')
    def test_fallback(self): self.assertEqual(HybridGameplayIntentClassifier(Fake()).classify('farm').intents,('economy',))
    def test_invalid(self): self.assertIsNone(HybridGameplayIntentClassifier().classify('').urgency)
    def test_zero(self):
        with self.assertRaises(ValueError): unit([0,0])
    def test_failure(self):
        class Bad(Fake):
            def embed(self,**kw): raise RuntimeError('offline')
        self.assertIsNone(HybridGameplayIntentClassifier(Bad()).classify('farm').urgency)
if __name__=='__main__': unittest.main()
