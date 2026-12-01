import unittest
from types import SimpleNamespace
from aura.voice.voice_coaching import VoiceCoachingSession

class Tests(unittest.TestCase):
    def make(self, transcript=True, answer=True, idle=False):
        events=[]
        class Listener:
            def listen(self, **kw):
                events.append('open')
                try:
                    if not idle: yield SimpleNamespace(audio=None,sample_rate=16000)
                finally: events.append('close')
        class Transcriber:
            def transcribe(self,*args):
                events.append('transcribe')
                return SimpleNamespace(success=transcript,text='question',processing_ms=1,error='failed')
        class Engine:
            def ask(self,q,c):
                events.append('ask')
                return {'success':answer,'text':'generated answer','error':'failed'}
        class Speaker:
            def speak(self,text): events.append(('speak',text))
        return VoiceCoachingSession(Listener(),Transcriber(),Engine(),Speaker(),cooldown=0,emit=lambda _:None),events
    def test_order(self):
        s,e=self.make(); self.assertEqual(s.turn()['status'],'success'); self.assertEqual(e,['open','close','transcribe','ask',('speak','generated answer')])
    def test_transcription_failure(self):
        s,e=self.make(transcript=False); self.assertEqual(s.turn()['status'],'error'); self.assertNotIn('ask',e)
    def test_reasoning_failure(self):
        s,e=self.make(answer=False); self.assertEqual(s.turn()['status'],'error'); self.assertEqual(e[-1],'ask')
    def test_idle(self):
        s,e=self.make(idle=True); self.assertEqual(s.turn()['status'],'idle'); self.assertEqual(e,['open','close'])
    def test_resume(self):
        s,e=self.make(); s.turn(); s.turn(); self.assertEqual(e.count('open'),2); self.assertEqual(e.count('close'),2)
if __name__=='__main__': unittest.main()
