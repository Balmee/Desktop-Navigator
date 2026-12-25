"""Replay saved transcripts only. No capture, microphone, playback or remote inference."""
import bisect
import json
import sys
import threading
from copy import copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path('tests').resolve()))
from run_fast_voice_b import create_coach, Conversation
from aura.live.session import LiveSession

root = Path('data/validation/fast_coaching_43b/20261225-225334')


def main():
    source = json.loads((root/'report.json').read_bytes())
    observations = source['live']['observations']
    times = [o['monotonic_timestamp'] for o in observations]
    coach = create_coach()
    coach.client._client.timeout = 60
    conv = Conversation(coach,'The Doorman')
    live = conv.live = LiveSession.__new__(LiveSession)
    live.lock = threading.Lock()
    live.scene = None
    clock = SimpleNamespace(monotonic=lambda:now)
    rows = []
    for i,turn in enumerate(source['turns'],1):
        now = turn.get('reasoning_start',turn['capture_end'])
        ctx = turn.get('live_context',{})
        j = bisect.bisect_right(times,now)-1
        if 'frame_id' in ctx:
            j = next(k for k,r in enumerate(observations) if r['frame_id']==ctx['frame_id'])
        obs = observations[j]
        now = max(now, times[j]+ctx.get('health_age_seconds',0))
        live.available = ctx.get('available',obs['frame_available'] and 0<=now-times[j]<1)
        live.epoch = turn.get('live_epoch',0)
        live.items = ctx.get('equipment',[])
        live.souls = ctx.get('available_souls') if ctx else obs.get('available_souls')
        live.match_seconds = ctx.get('match_seconds') if ctx else obs.get('match_seconds')
        live.last_clock = None
        for k in range(j,-1,-1):
            if not observations[k]['frame_available'] or now-times[k]>30:
                break
            if observations[k]['match_seconds'] is not None:
                live.last_clock = observations[k]['match_seconds'],times[k]
                break
        health = ctx.get('health_fraction',obs.get('health_fraction'))
        live.current = (SimpleNamespace(monotonic_timestamp=times[j],frame_id=obs['frame_id'],
                                        health_fraction=health,health_detected=health is not None),
                        SimpleNamespace(health_trends=[]),None)
        draft = copy(conv)
        draft.facts = conv.facts.copy()
        draft.history = conv.history.copy()
        with patch('aura.voice.conversation.time',clock),patch('aura.live.session.time',clock):
            original = live.context
            def context(snap):
                s,v,e = original(snap)
                if v['available']:
                    v['health_trends'] = ctx.get('health_trends',[])
                return s,v,e
            with patch.object(live,'context',context):
                result = draft.ask(turn['raw_transcript'])
            if turn['outcome']=='played' and result.get('success'):
                draft.commit(result)
                conv = draft
        row = dict(turn=i,original=turn.get('text'),outcome=turn['outcome'],
                   reconstructed=not bool(ctx),result=result)
        rows.append(row)
        print(i,result.get('mode'),result.get('text') or result.get('error'),flush=True)
        if i%10==0 or i==len(source['turns']):
            (root/'replay-44d.json').write_text(json.dumps(rows,indent=1,default=str),encoding='utf8')


if __name__=='__main__':
    main()
