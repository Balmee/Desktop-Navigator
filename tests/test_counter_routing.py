import sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.fast_routing import FastClassifier
from aura.knowledge.mechanics_guard import MechanicsGuard
class Tests(unittest.TestCase):
    def test_routes(self):
        for q,expected in [('How do I counter Victor?','counter_build'),("I'm laning against Victor",'counter_build'),('How do I stop him from flying?','counter_build'),('When should I go back to buy?','economy'),('What shop should I go to?','economy'),('How should I fight Victor?','engagement'),('What should I buy?','build')]:
            with self.subTest(q=q): self.assertEqual(FastClassifier().classify(q)['intents'][0],expected)
    def test_ownership(self):
        g=MechanicsGuard(SimpleNamespace(rows={'ability':[(SimpleNamespace(name='Pain Battery',owners=((66,'Victor'),)),())]}))
        with self.assertRaises(ValueError): g.validate('Use Pain Battery to heal','Victor',{'player_hero':'Infernus'},False)
        g.validate('Avoid Pain Battery','Victor',{'player_hero':'Infernus'},False)
        g.validate('Use Pain Battery','Victor',{'player_hero':'Victor'},False)
if __name__=='__main__': unittest.main()
