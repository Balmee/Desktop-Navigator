"""Local utterance-level acoustic prefilter. No model downloads here."""
import time
import numpy as np

class AcousticGate:
    def __init__(self, model, threshold=.5, followup_seconds=10):
        if not 0 < threshold <= 1: raise ValueError('Invalid threshold')
        self.model=model; self.threshold=threshold; self.followup_seconds=followup_seconds
        self.until=0
    def arm(self, now): self.until=now+self.followup_seconds
    def clear(self): self.until=0
    def check(self, audio, now):
        if self.until and now <= self.until:
            self.clear(); return True, {'status':'followup','ms':0}
        self.clear(); start=time.perf_counter(); self.model.reset()
        pcm=(np.clip(audio,-1,1)*32767).astype(np.int16)
        score=0.; hit=False
        for i in range(0,len(pcm),1280):
            block=pcm[i:i+1280]; block=np.pad(block,(0,1280-len(block)))
            scores=self.model.predict(block)
            score=max(score,max((float(v) for v in scores.values()),default=0.))
            if score>=self.threshold: hit=True; break
        return hit, {'status':'acoustic_hit' if hit else 'acoustic_reject','score':score,'ms':(time.perf_counter()-start)*1000}

def load_gate(path, threshold):
    from pathlib import Path
    if not Path(path).is_file(): raise FileNotFoundError('Supply a trained local Hey AURA openWakeWord ONNX model: '+path)
    from openwakeword.model import Model
    return AcousticGate(Model(wakeword_models=[path],inference_framework='onnx'),threshold)
