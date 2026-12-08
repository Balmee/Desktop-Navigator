"""Responsive headset session; microphone remains active during inference/playback."""
import argparse,json,queue,threading,time
from pathlib import Path
from datetime import datetime
from run_advanced_coach import Client, KnowledgeRetriever, EntityResolver, GroundedRouter, StrategyRetriever, MechanicsRanker
from aura.knowledge.fast_coach import FastCoach
from aura.knowledge.fast_routing import FastClassifier, LexicalOnly

def create_coach():
    client=Client(host='http://127.0.0.1:11434',timeout=5,trust_env=False,follow_redirects=False)
    db='data/knowledge/deadlock.sqlite3'; retriever=KnowledgeRetriever(db)
    router=GroundedRouter(FastClassifier(),EntityResolver(db),retriever,LexicalOnly(StrategyRetriever('data/knowledge/strategy/reviewed/corpus.json')))
    return FastCoach(router,MechanicsRanker(retriever),client)

from aura.voice.conversation import Conversation,LatestWorker

def main():
    print("AURA Release 4.3B | LIVE coaching | Say Hey AURA", flush=True)
    from aura.live.wake_gate import WakeGate
    from aura.live.session import LiveSession
    from aura.live.speech_gate import reject_reason
    p=argparse.ArgumentParser(); p.add_argument('--silence-ms',type=int,default=320); p.add_argument('--microphone',type=int,default=1); p.add_argument('--player-hero'); p.add_argument('--text',action='store_true'); p.add_argument('--text-only',action='store_true'); p.add_argument('--no-warmup',action='store_true'); p.add_argument('--hz',type=float,default=10); p.add_argument('--vision-interval',type=float,default=5); p.add_argument('--no-vision',action='store_true'); p.add_argument('--wake-model'); p.add_argument('--wake-threshold',type=float,default=.5); p.add_argument('--whisper-model',default='models/whisper/small.en'); p.add_argument('--cpu-threads',type=int,default=4); a=p.parse_args()
    acoustic=None; acoustic_events=[]
    if a.wake_model and not a.text:
        from aura.voice.acoustic_gate import load_gate
        acoustic=load_gate(a.wake_model,a.wake_threshold)
    print('Wake mode:', 'acoustic prefilter + text confirmation' if acoustic else 'legacy transcription gate',flush=True)
    coach=create_coach(); warmup={}
    if not a.no_warmup:
        t=time.perf_counter()
        try: Client(host='http://127.0.0.1:11434',timeout=90,trust_env=False,follow_redirects=False).chat(model=coach.model,messages=[{'role':'user','content':'Reply ready.'}],options={'num_ctx':4096,'num_predict':8},keep_alive=-1); warmup['success']=True
        except Exception as e: warmup.update(success=False,error=str(e))
        warmup['ms']=(time.perf_counter()-t)*1000
        if not warmup['success']: raise RuntimeError('Warmup failed: '+warmup['error'])
        print('Model ready:',warmup,flush=True)
    conv=Conversation(coach,a.player_hero); results=queue.Queue(); reports=[]; stop=threading.Event(); speaking=threading.Event(); listener=None; speaker=None
    worker=LatestWorker(conv,results.put)
    if not a.text_only:
        from aura.voice.speech_synthesis import PiperSpeechSynthesizer
        speaker=PiperSpeechSynthesizer(speed=1.15)
    if not a.text:
        from aura.voice.speech_listener import SpeechListener,SpeechListenerConfig
        from aura.voice.speech_transcription import SpeechTranscriber,SpeechTranscriptionConfig
        from aura.voice.voice_coaching import DOMAIN_PROMPT
        listener=SpeechListener(SpeechListenerConfig(device=a.microphone,silence_ms=a.silence_ms)); transcriber=SpeechTranscriber(SpeechTranscriptionConfig(initial_prompt=DOMAIN_PROMPT,model_path=a.whisper_model,cpu_threads=a.cpu_threads))
    live=LiveSession(a.hz,a.vision_interval,False); conv.live=live; rejected=[]; recent=['',0.]; live.start()
    incoming=queue.Queue(maxsize=1)
    wake=WakeGate(); wake_events=[]
    audio_queue=queue.Queue(maxsize=2); audio_drops=[]
    def collect_audio():
        try:
            for u in listener.listen():
                if stop.is_set(): break
                try: audio_queue.put_nowait(u)
                except queue.Full:
                    try: audio_drops.append(audio_queue.get_nowait().utterance_id)
                    except queue.Empty: pass
                    audio_queue.put_nowait(u)
        except Exception as e:
            rejected.append({'reason':'capture_error','error':str(e)}); stop.set()
    if listener: threading.Thread(target=collect_audio,daemon=True).start()
    def capture():
        try:
            while not stop.is_set():
                if a.text: text=input('You: ').strip(); end=time.monotonic(); ms=0
                else:
                    try: u=audio_queue.get(timeout=.1)
                    except queue.Empty: continue
                    end=u.completed_at
                    if time.monotonic()-end>2:
                        audio_drops.append(u.utterance_id); continue
                    if acoustic:
                        allowed,event=acoustic.check(u.audio,time.monotonic()); event['utterance_id']=u.utterance_id; acoustic_events.append(event)
                        if not allowed: continue
                    t=transcriber.transcribe(u.audio,u.sample_rate)
                    reason=reject_reason(u,t,recent[0] if speaking.is_set() or time.monotonic()-recent[1]<3 else '')
                    if reason:
                        rejected.append(dict(reason=reason,utterance=u.metadata(),transcription=t.to_dict())); continue
                    text=t.text.strip(); ms=t.processing_ms
                if not text:continue
                if not a.text:
                    text,status=wake.accept(text,time.monotonic())
                    wake_events.append({"status":status,"time":time.monotonic()})
                    if status=="activated":
                        if acoustic: acoustic.arm(time.monotonic())
                        print("AURA listening...",flush=True)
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
            if latest and time.monotonic()-latest[0]>5:
                r['deadline_original']=dict(r)
                r.update(success=False,text=None,error="Response deadline exceeded")
            if r.get('live_epoch') is not None and r['live_epoch']!=live.epoch:continue
            r['post_capture_to_response_ms']=(time.monotonic()-latest[0])*1000 if latest else None; r['transcription_ms']=latest[1] if latest else None
            if not r.get('success') and r.get('error') != 'Response deadline exceeded':
                r['delivery_notice']='I could not verify that advice.'
            reports.append(r);print('AURA:',r.get('text') or r.get('error'))
            if speaker and (r.get('text') if r.get('success') else r.get('delivery_notice')):
                if playback and playback.is_alive():speaker.stop();playback.join(timeout=.2)
                if playback and playback.is_alive():r['speech_skipped']='previous playback still active';continue
                def play(result,end):
                    speaking.set(); start=time.monotonic(); recent[0]=result.get('text') or result['delivery_notice']
                    try:
                        import sounddevice as sd
                        audio,rate=speaker.synthesize(recent[0])
                        result['synthesis_ms']=(time.monotonic()-start)*1000
                        if not incoming.empty() or stop.is_set(): return
                        result['post_capture_to_playback_submit_ms']=(time.monotonic()-end)*1000
                        sd.play(audio,samplerate=rate,device=speaker.output_device,blocking=True)
                    except Exception as e:result['speech_error']=str(e)
                    finally:result['playback_ms']=(time.monotonic()-start)*1000;recent[1]=time.monotonic(); speaking.clear()
                playback=threading.Thread(target=play,args=(r,latest[0]),daemon=True);playback.start()
    except KeyboardInterrupt:pass
    finally:
        stop.set();worker.close();live.close()
        if listener:listener.stop()
        if speaker:speaker.stop()
        if playback:playback.join(timeout=2)
        path=Path('data/validation/fast_coaching_43b')/datetime.now().strftime('%Y%m%d-%H%M%S')/'report.json';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps({'release':'4.3B','wake_events':wake_events,'acoustic_events':acoustic_events,'whisper_model':a.whisper_model,'warmup':warmup,'turns':reports,'rejected_speech':rejected,'audio_drops':audio_drops,'listener_status':listener.get_status() if listener else None,'live':live.report()},indent=2,default=str),encoding='utf-8');print(path)
if __name__=='__main__':main()
