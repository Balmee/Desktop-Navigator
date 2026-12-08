import sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.mechanics_guard import MechanicsGuard
from aura.knowledge.fast_routing import FastClassifier
class Tests(unittest.TestCase):
    def setUp(self):
        self.guard=MechanicsGuard(SimpleNamespace(rows={'ability':[(SimpleNamespace(name='Ground Strike',owners=((2,'Lash'),)),()),(SimpleNamespace(name='Flame Dash',owners=((1,'Infernus'),)),())]}))
    def test_reject(self):
        for advice,q in [('Parry it','How do I beat the Walker?'),('Parry the Walker','Walker'),('Use Smoke Bomb','Escape'),('Use Ground Strike','Lash just ulted me'),('Use Flame Dash','Escape')]:
            with self.subTest(advice=advice),self.assertRaises(ValueError): self.guard.validate(advice,q,{'player_hero':'Infernus'},True)
    def test_accept(self):
        self.guard.validate('Wait for your trooper wave.','Walker',{},True)
        self.guard.validate('Parry its melee attack.','Guardian',{},True)
    def test_route(self):
        for q in ['How do I beat a Walker?','I am alone against the Guardian','I just got altered by Lash','I have no minions']:
            self.assertEqual(FastClassifier().classify(q)['intents'],['engagement'])
if __name__=='__main__':unittest.main()
