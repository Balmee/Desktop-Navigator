import unittest
import numpy as np
from aura.voice.acoustic_gate import AcousticGate
class Fake:
    def __init__(self,score): self.score=score
    def reset(self): pass
    def predict(self,block):
        assert block.shape==(1280,) and block.dtype==np.int16
        return {'aura':self.score}
class Tests(unittest.TestCase):
    def test_hit(self): self.assertTrue(AcousticGate(Fake(.8)).check(np.zeros(512),1)[0])
    def test_reject(self): self.assertFalse(AcousticGate(Fake(.1)).check(np.zeros(512),1)[0])
    def test_followup(self):
        g=AcousticGate(Fake(.1));g.arm(1);self.assertTrue(g.check(np.zeros(512),2)[0]);self.assertFalse(g.check(np.zeros(512),3)[0]);g.arm(4);self.assertFalse(g.check(np.zeros(512),15)[0])
if __name__=='__main__': unittest.main()
