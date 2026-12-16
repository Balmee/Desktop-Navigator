"""Replay saved transcript and HUD evidence locally. No audio or live capture."""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from dataclasses import replace
from run_fast_voice_b import create_coach, Conversation, TurnManager, summarize
from aura.knowledge.context_evidence import ContextFact, Source


class Replay:
    epoch = 1
    def context(self, snapshot):
        live = self.turn.get('live_context') or {}
        health = live.get('health_fraction')
        if live.get('available') and health is not None:
            fact = ContextFact('health_fraction', health, Source.COMPUTER_VISION,
                               snapshot.now-live['health_age_seconds'], snapshot.session_id, 1, 'replayed')
            snapshot = replace(snapshot, facts=(*snapshot.facts, fact))
        return snapshot, live, self.turn.get('live_epoch')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    source = json.loads(args.report.read_text(encoding='utf8'))
    coach = create_coach()
    conv = Conversation(coach, 'Infernus')
    conv.live = Replay()
    path = Path('data/validation/replay_43b3') / datetime.now().strftime('%Y%m%d-%H%M%S') / 'report.json'
    path.parent.mkdir(parents=True)
    rows = []
    worker = TurnManager(conv, rows)
    times = {o['frame_id']:o['monotonic_timestamp'] for o in source['live']['observations']}
    previous = None
    elapsed = 0
    for n, turn in enumerate(source['turns'], 1):
        # Preserve approximate elapsed game time for expiring conversation facts.
        frame = (turn.get('live_context') or {}).get('frame_id')
        if previous in times and frame in times:
            gap = max(0, times[frame] - times[previous] - elapsed)
            for key, fact in conv.facts.items():
                conv.facts[key] = replace(fact, observed_at=fact.observed_at-gap)
        previous = frame
        conv.live.turn = turn
        start = time.monotonic()
        req = worker.submit(turn.get('raw_transcript') or turn['transcript'], start, turn=n)
        while worker.current:
            ready = worker.poll()
            if ready:
                if turn.get('outcome') == 'superseded' or turn.get('speech_skipped'):
                    worker.cancel('source_interrupted')
                else:
                    worker.finish(req, ready[2], 'displayed')
                break
            time.sleep(.005)
        elapsed = time.monotonic()-start
        result = rows[-1]
        result['replay_ms'] = elapsed*1000
        print(n, result.get('text') or result.get('error'), flush=True)
    worker.close()
    path.write_text(json.dumps(dict(source=str(args.report), mode='text_replay', summary=summarize(rows), turns=rows), indent=2), encoding='utf8')
    print(path)


if __name__ == '__main__':
    main()
