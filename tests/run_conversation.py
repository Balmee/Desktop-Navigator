import argparse, json, queue, threading, time
from pathlib import Path
from datetime import datetime
from run_advanced_coach import create_coach
from aura.voice.conversation import Conversation, LatestWorker

def main():
    p=argparse.ArgumentParser(); p.add_argument('--microphone',type=int,default=1); p.add_argument('--player-hero'); p.add_argument('--text',action='store_true'); p.add_argument('--text-only',action='store_true'); a=p.parse_args()
    coach=create_coach(); conv=Conversation(coach,a.player_hero); results=queue.Queue(); reports=[]
    worker=LatestWorker(conv,results.put)
    listener=None; speaker=None
    if not a.text_only:
        from aura.voice.speech_synthesis import PiperSpeechSynthesizer
        speaker=PiperSpeechSynthesizer()
    if not a.text:
        from aura.voice.speech_listener import SpeechListener,SpeechListenerConfig
        from aura.voice.speech_transcription import SpeechTranscriber,SpeechTranscriptionConfig
        from aura.voice.voice_coaching import DOMAIN_PROMPT
        listener=SpeechListener(SpeechListenerConfig(device=a.microphone,silence_ms=896)); transcriber=SpeechTranscriber(SpeechTranscriptionConfig(initial_prompt=DOMAIN_PROMPT))
    try:
        while True:
            if a.text: text=input('You: ').strip()
            else:
                print('Listening...'); stream=listener.listen(duration_seconds=30)
                try: u=next(stream,None)
                finally: stream.close()
                if u is None: continue
                t=transcriber.transcribe(u.audio,u.sample_rate)
                if not t.success: print(t.error); continue
                text=t.text.strip(); print('You:',text)
            if text.lower() in ('exit','quit','stop session'):break
            if not text:continue
            worker.submit(text); print('Thinking...')
            while True:
                try:r=results.get(timeout=.2);break
                except queue.Empty:pass
            reports.append(r); print('AURA:',r.get('text') or r.get('error'))
            if speaker and r.get('success') and r.get('text'):speaker.speak(r['text'])
    except KeyboardInterrupt: pass
    finally:
        worker.close()
        if listener:listener.stop()
        if speaker:speaker.stop()
        path=Path('data/validation/conversation')/datetime.now().strftime('%Y%m%d-%H%M%S')/'report.json'; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(reports,indent=2,default=str),encoding='utf-8'); print(path)
if __name__=='__main__':main()
