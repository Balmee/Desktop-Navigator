"""Read-only live evidence, single capture, bounded asynchronous vision."""
import time, threading, uuid
from collections import deque
from dataclasses import asdict
from aura.perception.continuous_perception import ContinuousPerceptionEngine
from aura.perception.vision_worker import AsyncVisionWorker
from aura.perception.compact_vision_analyser import CompactVisionAnalyser
from aura.gameplay.state_builder import GameplayStateBuilder
from aura.gameplay.temporal_tracker import TemporalStateTracker
from aura.gameplay.signal_filter import HealthSignalFilter
from aura.gameplay.event_detector import GameplayEventDetector
from aura.knowledge.context_evidence import ContextFact, ContextSnapshot, Source

class LiveSession:
    def __init__(self,hz=10,vision_interval=5,vision=True):
        self.equipment = None
        self.souls_reader = None
        self.map_shadow = None
        self.clock_reader = None
        self.match_seconds = None
        self.souls = None
        self.items = []
        self.equipment_error = None
        self.engine=ContinuousPerceptionEngine(target_hz=hz)
        self.builder=GameplayStateBuilder(); self.tracker=TemporalStateTracker(); self.filter=HealthSignalFilter(); self.detector=GameplayEventDetector()
        self.worker=AsyncVisionWorker(CompactVisionAnalyser()) if vision else None
        self.interval=vision_interval; self.last_submit=0.; self.lock=threading.Lock(); self.stop_event=threading.Event()
        self.current=None; self.scene=None; self.epoch=0; self.available=False; self.frame=None
        self.observations=deque(maxlen=36000); self.events=deque(maxlen=2000); self.results=deque(maxlen=1000); self.error=None
        self.thread=threading.Thread(target=self.run,daemon=True)
    def start(self):
        if self.worker:self.worker.start()
        self.thread.start()
    def run(self):
        try:
            while not self.stop_event.is_set():
                start=time.monotonic(); o=self.engine.observe_once(); t=self.tracker.update(self.builder.build(o)); s=self.filter.update(t); e=self.detector.update(t,s)
                if self.equipment:
                    try:
                        from aura.perception.equipment import tab_down
                        frame = self.engine.last_image if o.frame_available else None
                        self.equipment.observe(frame,tab_down(),o.monotonic_timestamp,o.frame_id)
                    except Exception as exc:
                        self.equipment_error = str(exc)
                        self.equipment = None
                souls = None
                if self.souls_reader:
                    souls = self.souls_reader.observe(
                        self.engine.last_image if o.frame_available else None, o.monotonic_timestamp)
                observation = o.to_dict()
                seconds = None
                if self.clock_reader:
                    seconds = self.clock_reader.observe(
                        self.engine.last_image if o.frame_available else None, o.monotonic_timestamp)
                    observation['match_seconds'] = seconds
                if self.map_shadow:
                    observation['map_shadow'] = self.map_shadow.observe(
                        self.engine.last_image if o.frame_available else None, o.monotonic_timestamp)
                if self.souls_reader:
                    observation['available_souls'] = souls
                with self.lock:
                    self.match_seconds = seconds
                    self.souls = souls
                    self.items = self.equipment.snapshot(time.monotonic()) if self.equipment else []
                    if o.frame_available != self.available:
                        self.epoch+=1; self.scene=None; self.available=o.frame_available
                        if self.worker:self.worker.invalidate(self.epoch)
                    self.current=(o,t,s); self.observations.append(observation); self.events.extend(asdict(x) for x in e.events)
                    if self.worker:
                        for r in self.worker.poll_results():
                            self.results.append(r.to_dict())
                            if self.available and r.continuity_id==self.epoch and r.status.value=='success':self.scene=r
                        if self.available and self.engine.last_image is not None and start-self.last_submit>=self.interval:
                            self.worker.submit(self.engine.last_image,o.frame_id,self.epoch,o.monotonic_timestamp,'periodic'); self.last_submit=start
                self.stop_event.wait(max(0,self.engine.interval-(time.monotonic()-start)))
        except Exception as exc:
            with self.lock:self.error=str(exc); self.available=False; self.scene=None; self.epoch+=1
    def context(self,snapshot):
        with self.lock:
            now=time.monotonic(); facts=list(snapshot.facts); data={'available':False}; epoch=self.epoch
            if self.available and self.current:
                o,t,s=self.current; age=now-o.monotonic_timestamp
                if 0<=age<1:
                    data={'available':True,'frame_id':o.frame_id,'health_fraction':o.health_fraction,'health_age_seconds':age,'health_trends':[asdict(x) for x in t.health_trends if x.available]}
                    if self.items:
                        data['equipment'] = self.items
                    if getattr(self,'match_seconds',None) is not None:
                        data['match_seconds'] = self.match_seconds
                    if self.souls is not None:
                        data['available_souls'] = self.souls
                        facts.append(ContextFact('available_souls', self.souls, Source.OCR,
                            o.monotonic_timestamp, snapshot.session_id, snapshot.continuity_id, uuid.uuid4().hex))
                    if o.health_detected and o.health_fraction is not None:
                        facts.append(ContextFact('health_fraction',o.health_fraction,Source.COMPUTER_VISION,o.monotonic_timestamp,snapshot.session_id,snapshot.continuity_id,uuid.uuid4().hex))
                    if self.scene and now-self.scene.captured_at<=5:
                        data['unverified_visual_scene']=self.scene.analysis.get('evidence'); data['scene_age_seconds']=now-self.scene.captured_at
            return ContextSnapshot(snapshot.session_id,snapshot.continuity_id,now,tuple(facts)),data,epoch
    def status(self):
        with self.lock:
            return dict(available=self.available, observations=len(self.observations), health=self.current[0].health_fraction if self.available and self.current else None, vision_results=len(self.results), equipment=len(self.items), equipment_error=self.equipment_error, error=self.error)
    def close(self):
        self.stop_event.set(); self.thread.join(3)
        if self.worker:self.worker.stop(timeout=2)
    def report(self):
        with self.lock:return dict(observations=list(self.observations),events=list(self.events),vision=list(self.results),equipment_error=self.equipment_error,error=self.error)
