import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.tactical_context import situation,validate_situation
class Tests(unittest.TestCase):
    def test_rapid(self):
        s=situation('Walker',dict(available=True,health_fraction=.52,health_age_seconds=.1,health_trends=[dict(available=True,window_seconds=3,observed_duration_seconds=2.9,change_pp=-41)]))
        self.assertTrue(s['survival_priority'])
        with self.assertRaises(ValueError):validate_situation('Keep shooting',s)
        validate_situation('Disengage',s)
        validate_situation('Prioritize disengaging immediately to avoid further damage.',s)
        validate_situation('Move backward while shooting to avoid damage and reset position.',s)
    def test_stale(self):
        self.assertFalse(situation('Walker',dict(available=True,health_fraction=.1,health_age_seconds=2))['survival_priority'])
    def test_support(self):
        s=situation('Walker with no minions',None)
        with self.assertRaises(ValueError):validate_situation('Shoot rapidly',s)
        validate_situation('Wait for troopers',s)
    def test_reported(self):
        self.assertTrue(situation('Two enemies are chasing me',None)['survival_priority'])
if __name__=='__main__':unittest.main()
