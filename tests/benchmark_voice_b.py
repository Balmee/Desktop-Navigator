"""Record once, compare local Whisper models on identical utterances."""
import argparse,json,time,re,statistics
from pathlib import Path
from aura.voice.speech_listener import SpeechListener,SpeechListenerConfig
from aura.voice.speech_transcription import SpeechTranscriber,SpeechTranscriptionConfig
from aura.voice.voice_coaching import DOMAIN_PROMPT

def wer(ref,hyp):
    a=re.findall(r'\w+',ref.lower()); b=re.findall(r'\w+',hyp.lower()); row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        new=[i]
        for j,y in enumerate(b,1): new.append(min(new[-1]+1,row[j]+1,row[j-1]+(x!=y)))
        row=new
    return row[-1]/max(1,len(a))
def main():
    p=argparse.ArgumentParser();p.add_argument('--microphone',type=int,default=1);p.add_argument('--models',nargs='+',required=True);a=p.parse_args()
    prompts=['Hey AURA, how do I counter Victor?','What should I buy against Abrams?','How do I stop Vindicta from flying?','I have sixteen hundred souls.','I am nearly dead and two enemies are chasing me.','Can I parry a Walker?']
    listener=SpeechListener(SpeechListenerConfig(device=a.microphone,silence_ms=320)); samples=[]
    for prompt in prompts:
        input('Press Enter, then say: '+prompt); stream=listener.listen(15)
        try: u=next(stream,None)
        finally: stream.close()
        if u is None: raise RuntimeError('No utterance captured; rerun benchmark')
        samples.append((prompt,u.audio))
    rows=[]
    for model in a.models:
        t=SpeechTranscriber(SpeechTranscriptionConfig(model_path=model,initial_prompt=DOMAIN_PROMPT));t.transcribe(samples[0][1])
        for ref,audio in samples:
            r=t.transcribe(audio);rows.append(dict(model=model,reference=ref,text=r.text,success=r.success,ms=r.processing_ms,wer=wer(ref,r.text or '')));print(rows[-1])
    path=Path('data/validation/voice_b')/str(int(time.time()))/'report.json';path.parent.mkdir(parents=True);path.write_text(json.dumps(rows,indent=2));print(path)
if __name__=='__main__':main()
