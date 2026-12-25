"""Hold H to ask the fast coach a question."""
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

from aura.voice.conversation import Conversation
from aura.voice.turn_manager import TurnManager, summarize

def main():
    print("AURA Release 4.4E.4 | LIVE coaching", flush=True)
    from aura.live.session import LiveSession
    from aura.live.speech_gate import reject_reason
    from aura.voice.speech_transcription import SpeechTranscriptionConfig
    p=argparse.ArgumentParser()
    p.add_argument('--inventory',action='store_true',help='Experimental 1080p personal inventory')
    p.add_argument('--inventory-profile',help='Calibrated HUD and Tab layout JSON')
    p.add_argument('--map-shadow',action='store_true',help='Log tentative minimap regions without advising on them')
    p.add_argument('--souls',action='store_true',help='Read confirmed 1080p match time and spendable souls from the HUD')
    p.add_argument('--no-capture', action='store_true')
    p.add_argument('--microphone',type=int,default=1); p.add_argument('--player-hero'); p.add_argument('--text',action='store_true'); p.add_argument('--text-only',action='store_true'); p.add_argument('--no-warmup',action='store_true'); p.add_argument('--hz',type=float,default=10); p.add_argument('--vision-interval',type=float,default=5); p.add_argument('--no-vision',action='store_true'); p.add_argument('--whisper-model',default=SpeechTranscriptionConfig.model_path); p.add_argument('--cpu-threads',type=int,default=4); a=p.parse_args()
    coach=create_coach(); warmup={}
    equipment = None
    if a.inventory or a.inventory_profile:
        from aura.perception.equipment import EquipmentReader
        if a.no_capture:
            p.error('Inventory requires game capture. Remove --no-capture.')
        requested = (a.player_hero or '').strip().casefold()
        heroes = {e.name.casefold(): e.name for e,_ in coach.router.resolver.rows['hero']}
        hero = heroes.get(requested) or heroes.get('the ' + requested)
        if not hero:
            p.error(f'Unknown or missing --player-hero {a.player_hero!r}. Use a hero name such as "The Doorman".')
        a.player_hero = hero
        equipment = EquipmentReader(hero,a.inventory_profile)
        print('Experimental inventory enabled. Tab rows:',len(equipment.layout['board']))
    if not a.no_warmup:
        t=time.perf_counter()
        try: Client(host='http://127.0.0.1:11434',timeout=90,trust_env=False,follow_redirects=False).chat(model=coach.model,messages=[{'role':'user','content':'Reply ready.'}],options={'num_ctx':4096,'num_predict':8},keep_alive=-1); warmup['success']=True
        except Exception as e: warmup.update(success=False,error=str(e))
        warmup['ms']=(time.perf_counter()-t)*1000
        if not warmup['success']: raise RuntimeError('Warmup failed: '+warmup['error'])
        print('Model ready:',warmup,flush=True)
    conv=Conversation(coach,a.player_hero); reports=[]; stop=threading.Event(); speaking=threading.Event(); listener=None; speaker=None
    worker=TurnManager(conv,reports)
    if not a.text_only:
        from aura.voice.speech_synthesis import PiperSpeechSynthesizer
        speaker=PiperSpeechSynthesizer(speed=1.15)
    if not a.text:
        from aura.voice.speech_listener import SpeechListenerConfig
        from aura.voice.push_to_talk import PushToTalkListener
        from aura.voice.speech_transcription import SpeechTranscriber
        from aura.voice.voice_coaching import DOMAIN_PROMPT
        listener=PushToTalkListener(SpeechListenerConfig(device=a.microphone)); transcriber=SpeechTranscriber(SpeechTranscriptionConfig(initial_prompt=DOMAIN_PROMPT,model_path=a.whisper_model,cpu_threads=a.cpu_threads))
        print("Loaded Whisper:", Path(transcriber.config.model_path).resolve(), flush=True)
    live=LiveSession(a.hz,a.vision_interval,False); conv.live=live; rejected=[]; recent=['',0.]
    if equipment:
        from aura.knowledge.purchase_plan import catalogue
        live.enable_equipment(equipment,catalogue(coach.router.retriever))
    if a.map_shadow:
        if a.no_capture:
            p.error('--map-shadow requires Deadlock capture')
        from aura.perception.minimap import MapReader
        live.map_shadow = MapReader()
    if a.souls:
        if a.no_capture:
            p.error('--souls requires Deadlock capture')
        from aura.perception.souls import SoulsReader
        from aura.perception.match_clock import MatchClock
        live.souls_reader = SoulsReader()
        live.clock_reader = MatchClock()
    if not a.no_capture:
        live.start()
    pressed_at = 0.0
    def interrupt():
        nonlocal pressed_at
        with worker.lock:
            pressed_at = time.monotonic()
            worker.cancel()
            if speaker and speaking.is_set():
                speaker.stop()
    audio_queue=queue.Queue(maxsize=2); audio_drops=[]
    def collect_audio():
        try:
            for u in listener.listen(on_press=interrupt, stopped=stop.is_set):
                if stop.is_set(): break
                try: audio_queue.put_nowait(u)
                except queue.Full:
                    try: audio_drops.append(audio_queue.get_nowait().utterance_id)
                    except queue.Empty: pass
                    audio_queue.put_nowait(u)
        except Exception as e:
            print('Microphone error:',e,flush=True)
            rejected.append({'reason':'capture_error','error':str(e)}); stop.set()
    if listener: threading.Thread(target=collect_audio,daemon=True).start()
    def capture():
        try:
            while not stop.is_set():
                metrics = {}
                if a.text:
                    text=input('You: ').strip()
                    end=time.monotonic()
                    interrupt()
                    ms=0
                else:
                    try: u=audio_queue.get(timeout=.1)
                    except queue.Empty: continue
                    end=u.completed_at
                    if time.monotonic()-end>2:
                        audio_drops.append(u.utterance_id); continue
                    metrics.update(utterance=u.metadata(), stt_start=time.monotonic())
                    t=transcriber.transcribe(u.audio,u.sample_rate)
                    metrics.update(stt_end=time.monotonic(), audio_queue_ms=(metrics['stt_start']-end)*1000)
                    reason=reject_reason(u,t,recent[0] if speaking.is_set() or time.monotonic()-recent[1]<3 else '')
                    if reason:
                        rejected.append(dict(reason=reason,utterance=u.metadata(),transcription=t.to_dict())); continue
                    text=t.text.strip(); ms=t.processing_ms
                if not text:continue
                with worker.lock:
                    if stop.is_set(): break
                    if not a.text and end < pressed_at:
                        audio_drops.append(u.utterance_id)
                        continue
                    if text.lower() in ('exit','quit','stop session'):
                        stop.set()
                        break
                    print('You:',text,flush=True)
                    worker.submit(text,end,transcription_ms=ms,**metrics)
        except EOFError:
            stop.set()
        except Exception as e:
            rejected.append(dict(reason='input_error',error=str(e)))
            print('Input error:',e)
            stop.set()

    def play(req, row, draft):
        import sounddevice as sd
        message = row.get('text') or row['delivery_notice']
        try:
            start = time.monotonic()
            audio,rate = speaker.synthesize(message)
            row['synthesis_ms'] = (time.monotonic()-start)*1000
            with worker.lock:
                if stop.is_set() or not worker.valid(req):
                    return
                recent[0] = message
                speaking.set()
                submitted = time.monotonic()
                sd.play(audio,samplerate=rate,device=speaker.output_device,blocking=False)
                row.update(outcome='playing', playback_submit=submitted,
                           post_capture_to_playback_submit_ms=(submitted-req.end)*1000)
            status = sd.wait()
            row['playback_end'] = time.monotonic()
            row['playback_ms'] = (row['playback_end']-submitted)*1000
            if status:
                row['speech_error'] = str(status)
            worker.finish(req,draft,'playback_error' if status else 'played')
        except Exception as exc:
            row['speech_error'] = str(exc)
            worker.finish(req,draft,'playback_error')
        finally:
            recent[1] = time.monotonic()
            speaking.clear()

    threading.Thread(target=capture,daemon=True).start()
    playback=None
    last_status=0
    try:
        while not stop.wait(.01):
            if time.monotonic()-last_status>=5:
                print("LIVE:",live.status(),flush=True)
                last_status=time.monotonic()
            with worker.lock:
                if worker.current and not worker.valid(worker.current) and speaking.is_set():
                    speaker.stop()
                if playback and playback.is_alive():
                    continue
                ready = worker.poll()
                if not ready:
                    continue
                req,row,draft = ready
                if row.get('mode')=='silent':
                    worker.finish(req,draft,'silent')
                    continue
                print('AURA:',row.get('text') or row.get('error'),flush=True)
                if speaker:
                    playback=threading.Thread(target=play,args=ready,daemon=True)
                    playback.start()
                else:
                    worker.finish(req,draft,'displayed')
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if listener:listener.stop()
        worker.close()
        if speaker:speaker.stop()
        if playback:playback.join(timeout=2)
        if not a.no_capture:
            live.close()
        path=Path('data/validation/fast_coaching_43b')/datetime.now().strftime('%Y%m%d-%H%M%S')/'report.json';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps({'release':'4.4E.4','summary':summarize(reports),'input_mode':'text' if a.text else 'hold_h','capture_enabled':not a.no_capture,'whisper_model':None if a.text else str(Path(transcriber.config.model_path).resolve()),'warmup':warmup,'turns':reports,'rejected_speech':rejected,'audio_drops':audio_drops,'listener_status':listener.get_status() if listener else None,'live':live.report()},indent=2,default=str),encoding='utf-8');print(path)
if __name__=='__main__':main()
