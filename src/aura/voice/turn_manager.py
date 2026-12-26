"""One reasoning slot, one pending request and delivery-scoped conversation changes."""
from copy import copy
from dataclasses import dataclass
import threading
import time
import uuid

from aura.knowledge.fast_routing import FastClassifier


@dataclass(frozen=True)
class Request:
    id: str
    text: str
    end: float
    epoch: int
    kind: str
    deadline: float


class TurnManager:
    def __init__(self, conversation, reports, clock=time.monotonic):
        self.conv, self.reports, self.clock = conversation, reports, clock
        self.lock = threading.Condition()
        self.current = self.pending = self.ready = None
        self.closed = False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _epoch(self):
        return self.conv.live.epoch if self.conv.live else 0

    def cancel(self, reason='superseded'):
        with self.lock:
            if self.current:
                self.row.update(outcome=reason, ended_at=self.clock())
            self.current = self.pending = self.ready = None

    def submit(self, text, end, **metrics):
        intent = FastClassifier().classify(text)['intents'][0]
        kind = ('urgent' if intent=='emergency_survival' else
                'tactical' if intent in ('engagement','disengagement') else 'standard')
        with self.lock:
            self.cancel()
            req = Request(uuid.uuid4().hex, text, end, self._epoch(), kind,
                          end + (5 if kind=='standard' else 2.5))
            self.current = self.pending = req
            self.row = dict(metrics, request_id=req.id, raw_transcript=text, capture_end=end,
                            request_class=kind, deadline=req.deadline, submitted_at=self.clock(),
                            outcome='pending')
            self.reports.append(self.row)
            self.lock.notify()
            return req

    def _run(self):
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.closed or self.pending)
                if self.closed:
                    return
                req, self.pending = self.pending, None
                if not self.valid(req):
                    continue
                row = self.row
                row.update(reasoning_start=self.clock(), queue_ms=(self.clock()-row['submitted_at'])*1000)
                draft = copy(self.conv)
                draft.facts = self.conv.facts.copy()
                draft.history = self.conv.history.copy()
            try:
                result = draft.ask(req.text)
            except Exception as exc:
                result = dict(success=False, error=str(exc))
            with self.lock:
                if self.valid(req) and row['outcome']=='pending' and not self.ready:
                    self.ready = (draft, result)

    def valid(self, req):
        with self.lock:
            if self.current != req or self.closed:
                return False
            if req.epoch != self._epoch():
                self.cancel('focus_changed')
                return False
            if self.row['outcome'] != 'playing' and self.clock() >= req.deadline:
                self.cancel('deadline')
                return False
            return True

    def poll(self):
        with self.lock:
            req = self.current
            if not req or not self.valid(req) or self.row['outcome'] != 'pending':
                return
            urgent = req.kind == 'urgent'
            if not self.ready and not (urgent and self.clock()-req.end >= 1.0):
                return
            draft, result = self.ready or (None, dict(success=False, error='urgent inference budget'))
            self.pending = self.ready = None
            if urgent and not result.get('success'):
                draft = None
                result = dict(success=True, mode='survival_fallback', recovery_reason=result.get('error'),
                              text='Disengage and break line of sight if you can.')
            self.row.update(result)
            if not result.get('success'):
                self.row['delivery_notice'] = 'I could not verify that advice.'
            self.row.update(outcome='responding', reasoning_end=self.clock(),
                            post_capture_to_response_ms=(self.clock()-req.end)*1000)
            return req, self.row, draft

    def finish(self, req, draft, outcome):
        with self.lock:
            if not self.valid(req):
                return
            row = self.row
            if draft and row.get('success') and outcome in ('played', 'displayed'):
                draft.commit(row)
                self.conv.facts, self.conv.opponent = draft.facts, draft.opponent
                self.conv.history = draft.history
                if hasattr(draft,'sales'):
                    self.conv.sales = draft.sales
            row.update(outcome=outcome, ended_at=self.clock())
            self.current = None

    def close(self):
        with self.lock:
            self.cancel('shutdown')
            self.closed = True
            self.lock.notify()
        self.thread.join(timeout=.25)


def summarize(rows):
    from collections import Counter
    from statistics import median, quantiles

    def stats(values):
        if not values:
            return {'n': 0}
        p95 = quantiles(values, n=100, method='inclusive')[94] if len(values)>1 else values[0]
        return dict(n=len(values), median_ms=round(median(values),2), p95_ms=round(p95,2))

    by_class = {}
    for kind in sorted({r['request_class'] for r in rows}):
        group = [r for r in rows if r['request_class']==kind]
        by_class[kind] = dict(total=len(group), outcomes=dict(Counter(r['outcome'] for r in group)),
            playback_submit=stats([r['post_capture_to_playback_submit_ms'] for r in group
                                   if 'post_capture_to_playback_submit_ms' in r]))
    return dict(total=len(rows), by_class=by_class,
                recoveries=dict(Counter(r['mode'] for r in rows if r.get('mode') in
                                        ('ownership_recovery','survival_fallback','clarification'))),
                notices=sum('delivery_notice' in r for r in rows),
                completed_success=sum(r.get('success') is True and r['outcome'] in ('played','displayed')
                                      for r in rows),
                transcription=stats([r['transcription_ms'] for r in rows if r.get('transcription_ms')]),
                response=stats([r['post_capture_to_response_ms'] for r in rows if 'post_capture_to_response_ms' in r]))
