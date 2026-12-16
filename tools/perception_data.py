"""Opt-in foreground capture and offline classical health baseline."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import uuid

from PIL import Image

ROOT = Path('data/perception')


def capture(observer, folder, index, scenario, hero, key_state=None):
    before = observer.detector.get_status()
    if not before['ready_for_observation']:
        return False
    window = before['active_window']
    tab = key_state() if key_state else None
    image = observer.capture_game_window()
    if key_state and key_state()!=tab:
        return False
    after = observer.detector.get_status()
    if image is None or not after['ready_for_observation'] or any(
            not window.get(k) or window[k] != after['active_window'].get(k) for k in ('pid','hwnd')):
        return False
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{index:06}.webp'
    meta = dict(session=folder.name, frame=index, utc=datetime.now(timezone.utc).isoformat(),
                width=image.width, height=image.height, scenario=scenario, hero=hero,
                source='foreground_deadlock', image=path.name)
    if key_state:
        meta.update(tab_held=tab,view_hint='scoreboard_candidate' if tab else 'hud_candidate')
    image.save(path, lossless=True)
    path.with_suffix('.json').write_text(json.dumps(meta,indent=2), encoding='utf8')
    return True


def collect(args):
    from aura.perception.deadlock_observer import DeadlockObserver
    if not (0 < args.hz <= 10 and 0 < args.seconds <= 600):
        raise ValueError('Use 0 < hz <= 10 and 0 < seconds <= 600')
    observer = DeadlockObserver()
    folder = ROOT / 'raw' / uuid.uuid4().hex
    key_state = None
    if args.equipment:
        from aura.perception.equipment import tab_down
        key_state = tab_down
    log = ROOT / 'collection_logs' / (folder.name+'.jsonl')
    log.parent.mkdir(parents=True,exist_ok=True)
    count = 0
    print('Saving visible Deadlock frames locally while foregrounded. Ctrl+C stops capture.')
    end = time.monotonic() + args.seconds
    try:
        while time.monotonic() < end:
            start = time.monotonic()
            saved = capture(observer, folder, count, args.scenario, args.hero, key_state)
            with log.open('a',encoding='utf8') as audit:
                audit.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),
                                            saved=saved, frame=count if saved else None))+'\n')
            count += saved
            time.sleep(max(0, min(end, start+1/args.hz)-time.monotonic()))
    except KeyboardInterrupt:
        pass
    print(count, 'frames saved', folder if count else '')


def replay(folder):
    from aura.perception.adaptive_health_estimator import AdaptiveHealthEstimator
    paths = sorted(folder.glob('*.webp')) or sorted(folder.glob('*/source.png'))
    if not paths:
        raise ValueError('Expected a captured session or health calibration folder')
    rows = []
    estimator = AdaptiveHealthEstimator()
    for path in paths:
        if path.name == 'source.png':
            estimator = AdaptiveHealthEstimator()  # independent calibration sessions
        with Image.open(path) as source:
            frame = source.convert('RGB')
        start = time.perf_counter()
        result = estimator.estimate(frame)
        rows.append(dict(image=str(path), size=frame.size, detected=result['detected'],
                         fraction=result.get('health_fraction'), reason=result.get('reason'),
                         ms=round((time.perf_counter()-start)*1000,2)))
    report = Path('data/validation/perception') / datetime.now().strftime('baseline-%Y%m%d-%H%M%S.json')
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(rows,indent=2), encoding='utf8')
    print(report, sum(r['detected'] for r in rows), 'detections in', len(rows), 'frames')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    record = modes.add_parser('collect')
    record.add_argument('--equipment',action='store_true',help='Tag normal and Tab-held frames for equipment calibration')
    record.add_argument('--scenario', required=True)
    record.add_argument('--hero', required=True)
    record.add_argument('--seconds', type=float, default=30)
    record.add_argument('--hz', type=float, default=1)
    modes.add_parser('replay').add_argument('folder', type=Path)
    args = parser.parse_args()
    if args.mode=='collect':
        collect(args)
    else:
        replay(args.folder)
