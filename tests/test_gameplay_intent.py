import sys, unittest, json
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.gameplay_intent import GameplayIntentClassifier, validate
class Fake:
    def __init__(self,value,done='stop'): self.value=value; self.done=done
    def chat(self,**kwargs): return SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.value)),done_reason=self.done)
def row(intents=['build'],urgency=3): return dict(intents=intents,urgency=urgency,reason='test')
class Tests(unittest.TestCase):
    def test_valid(self): self.assertEqual(validate(row())[:2],(('build',),3))
    def test_emergency(self): self.assertEqual(validate(row(['emergency_survival'],3))[1],0)
    def test_boolean(self): self.assertRaises(ValueError,validate,row(urgency=True))
    def test_unknown(self): self.assertRaises(ValueError,validate,row(['invented']))
    def test_duplicate(self): self.assertRaises(ValueError,validate,row(['build','build']))
    def test_exclusive(self): self.assertRaises(ValueError,validate,row(['out_of_domain','build']))
    def test_success(self): self.assertEqual(GameplayIntentClassifier(Fake(row())).classify('What should I buy?').maximum_words,40)
    def test_truncated(self): self.assertIsNotNone(GameplayIntentClassifier(Fake(row(),'length')).classify('buy?').error)
    def test_invalid_context(self): self.assertIsNotNone(GameplayIntentClassifier(Fake(row())).classify('buy?',[]).error)
    def test_invalid_question(self): self.assertIsNotNone(GameplayIntentClassifier(Fake(row())).classify('').error)
if __name__=='__main__': unittest.main()
