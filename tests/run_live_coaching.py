"""Responsive headset session; microphone remains active during inference/playback."""
import argparse,json,queue,threading,time
from pathlib import Path
from datetime import datetime
from run_advanced_coach import create_coach
from aura.voice.conversation import Conversation,LatestWorker

def main():
    print("AURA Release 4.1 | LIVE coaching | Say Hey AURA", flush=True)
    from aura.live.wake_gate import WakeGate
    from aura.live.session import LiveSession
    from aura.live.speech_gate import reject_reason
    p=argparse.ArgumentParser(); p.add_argument('--microphone',type=int,default=1); p.add_argument('--player-hero'); p.add_argument('--text',action='store_true'); p.add_argument('--text-only',action='store_true'); p.add_argument('--no-warmup',action='store_true'); p.add_argument('--hz',type=float,default=10); p.add_argument('--vision-interval',type=float,default=5); p.add_argument('--no-vision',action='store_true'); a=p.parse_args()
    coach=create_coach(); warmup={}
    if not a.no_warmup:
        t=time.perf_counter()
        try: coach.client.chat(model=coach.model,messages=[],keep_alive='30m'); warmup['success']=True
        except Exception as e: warmup.update(success=False,error=str(e))
        warmup['ms']=(time.perf_counter()-t)*1000
    conv=Conversation(coach,a.player_hero); results=queue.Queue(); reports=[]; stop=threading.Event(); speaking=threading.Event(); listener=None; speaker=None
    worker=LatestWorker(conv,results.put)
    if not a.text_only:
        from aura.voice.speech_synthesis import PiperSpeechSynthesizer
        speaker=PiperSpeechSynthesizer()
    if not a.text:
        from aura.voice.speech_listener import SpeechListener,SpeechListenerConfig
        from aura.voice.speech_transcription import SpeechTranscriber,SpeechTranscriptionConfig
        from aura.voice.voice_coaching import DOMAIN_PROMPT
        listener=SpeechListener(SpeechListenerConfig(device=a.microphone,silence_ms=896)); transcriber=SpeechTranscriber(SpeechTranscriptionConfig(initial_prompt=DOMAIN_PROMPT))
    live=LiveSession(a.hz,a.vision_interval,not a.no_vision); conv.live=live; rejected=[]; recent=['',0.]; live.start()
    incoming=queue.Queue(maxsize=1)
    wake=WakeGate(); wake_events=[]
    def capture():
        try:
            while not stop.is_set():
                if a.text: text=input('You: ').strip(); end=time.monotonic(); ms=0
                else:
                    stream=listener.listen(duration_seconds=30)
                    try:u=next(stream,None)
                    finally:stream.close()
                    if u is None:continue
                    end=time.monotonic(); t=transcriber.transcribe(u.audio,u.sample_rate)
                    reason=reject_reason(u,t,recent[0] if speaking.is_set() or time.monotonic()-recent[1]<3 else '')
                    if reason:
                        rejected.append(dict(reason=reason,utterance=u.metadata(),transcription=t.to_dict())); continue
                    text=t.text.strip(); ms=t.processing_ms
                if not text:continue
                if not a.text:
                    text,status=wake.accept(text,time.monotonic())
                    wake_events.append({"status":status,"time":time.monotonic()})
                    if status=="activated": print("AURA listening...",flush=True)
                    if not text:continue
                if text.lower() in ('exit','quit','stop session'):stop.set();break
                worker.invalidate()
                if speaker and speaking.is_set():speaker.stop()
                while True:
                    try:incoming.get_nowait()
                    except queue.Empty:break
                incoming.put_nowait((text,end,ms))
        except Exception as e: print('Input error:',e);stop.set()
    threading.Thread(target=capture,daemon=True).start()
    playback=None; latest=None; last_status=0
    try:
        while not stop.is_set():
            if time.monotonic()-last_status>=5:
                print("LIVE:",live.status(),flush=True); last_status=time.monotonic()
            try:
                text,end,ms=incoming.get_nowait(); latest=(end,ms); print('You:',text); worker.submit(text)
            except queue.Empty:pass
            try:r=results.get(timeout=.05)
            except queue.Empty:continue
            if not incoming.empty():continue
            if r.get('live_epoch') is not None and r['live_epoch']!=live.epoch:continue
            r['post_capture_to_response_ms']=(time.monotonic()-latest[0])*1000 if latest else None; r['transcription_ms']=latest[1] if latest else None
            reports.append(r);print('AURA:',r.get('text') or r.get('error'))
            if speaker and r.get('success') and r.get('text'):
                if playback and playback.is_alive():speaker.stop();playback.join(timeout=.2)
                if playback and playback.is_alive():r['speech_skipped']='previous playback still active';continue
                def play(result):
                    speaking.set(); start=time.monotonic(); recent[0]=result['text']
                    try:speaker.speak(result['text'])
                    except Exception as e:result['speech_error']=str(e)
                    finally:result['playback_ms']=(time.monotonic()-start)*1000;recent[1]=time.monotonic(); speaking.clear()
                playback=threading.Thread(target=play,args=(r,),daemon=True);playback.start()
    except KeyboardInterrupt:pass
    finally:
        stop.set();worker.close();live.close()
        if listener:listener.stop()
        if speaker:speaker.stop()
        if playback:playback.join(timeout=2)
        path=Path('data/validation/live_coaching')/datetime.now().strftime('%Y%m%d-%H%M%S')/'report.json';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps({'release':'4.1','wake_events':wake_events,'warmup':warmup,'turns':reports,'rejected_speech':rejected,'live':live.report()},indent=2,default=str),encoding='utf-8');print(path)
if __name__=='__main__':main()
