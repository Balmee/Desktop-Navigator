"""Same-frame classical and C45 shadow reads. No coach actions or voice input."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
from PIL import Image
import psutil
from aura.perception.adaptive_health_estimator import AdaptiveHealthEstimator
from aura.perception.learned.sequence import HealthSequence
from aura.knowledge.tactical_context import health_band

OUT = Path("data/validation/perception/c7")
ROOT = Path("data/perception")
BEBOP = ROOT/"raw/eccf52f164cf4d7388ba11f7a67e34fb"
BOX = (400,640,600,940)
clock = time.perf_counter


def receive(proc):
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("Neural worker exited unexpectedly")
    return json.loads(line)


@contextmanager
def worker(device):
    start = clock()
    proc = subprocess.Popen([r".venv-training\Scripts\python.exe","tools/health_worker.py",device],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                info = pool.submit(receive, proc).result(timeout=90)
                info["startup_s"] = clock()-start
                yield proc,pool,info
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
    finally:
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def infer(proc, image, start):
    crop = image.crop(BOX).convert("RGB")
    proc.stdin.write(crop.tobytes())
    proc.stdin.flush()
    result = receive(proc)
    result["roundtrip_ms"] = (clock()-start)*1000
    return result


class Pair:
    def __init__(self):
        self.classic = AdaptiveHealthEstimator()
        self.guard = HealthSequence()
        self.last = None

    def run(self, image, handles, timestamp):
        proc,pool,_ = handles
        start = clock()
        task = pool.submit(infer, proc, image, start)
        old = self.classic.estimate(image)
        classical_ms = (clock()-start)*1000
        neural = task.result(timeout=15)
        raw = self.guard.update(neural["value"],neural["confidence"])
        adjusted,flag = self.adjust(image, raw, timestamp)
        return dict(classical=old["health_fraction"], reason=old.get("reason"), raw=raw,
                    adjusted=adjusted, status=flag, classical_ms=classical_ms,
                    pair_ms=(clock()-start)*1000, **neural)

    def adjust(self, image, raw, timestamp):
        previous = self.last
        self.last = (timestamp, raw)
        if raw is None:
            return None, "unknown"
        estimate = raw
        if previous and previous[1] is not None:
            dt = timestamp-previous[0]
            rise = raw-previous[1]
            if .2 <= dt <= 1.5 and .03 <= rise <= .20 and raw < .95:
                # Require a green healing readout in addition to a rising bar.
                rgb = np.asarray(image.crop((510,640,600,713)), dtype=np.int16)
                red,green,blue = rgb.transpose(2,0,1)
                if np.count_nonzero((green>165)&(green-red>45)&(green-blue>36)) >= 80:
                    estimate = min(1., raw+min(.045, .4*rise/dt))
        # Keep the uncertain band explicit, including threshold crossings.
        return estimate, health_band(estimate, raw)


def summary(rows):
    stats = {}
    for key in ("classical_ms","predict_ms","worker_ms","roundtrip_ms","pair_ms","capture_ms","cycle_ms"):
        if rows and key in rows[0]:
            values = [r[key] for r in rows]
            stats[key] = dict(zip(("median","p95","max"),np.percentile(values,[50,95,100]).round(3).tolist()))
    if rows:
        stats.update({key:max(r[key] for r in rows) for key in ("allocated_peak","reserved_peak")})
    return stats


def save(folder, info, rows):
    report = dict(info=info, frames=len(rows), timing=summary(rows))
    (folder/"summary.json").write_text(json.dumps(report,indent=2))
    print(folder,report,flush=True)


def benchmark(device):
    folder = OUT/("benchmark-"+device)
    folder.mkdir(parents=True,exist_ok=True)
    paths = sorted(BEBOP.glob("*.webp"))
    labels = json.loads((ROOT/"annotations"/(BEBOP.name+".json")).read_bytes())["frames"]
    rows = []
    with worker(device) as handles:
        proc,_,info = handles
        child = psutil.Process(info["pid"])
        parent = psutil.Process()
        pair = Pair()
        for p in paths[:5]:
            with Image.open(p) as im:
                pair.run(im.convert("RGB"),handles,0)
        pair = Pair()
        for p in paths:
            t = datetime.fromisoformat(json.loads(p.with_suffix(".json").read_bytes())["utc"]).timestamp()
            with Image.open(p) as im:
                image = im.convert("RGB")
            r = pair.run(image,handles,t)
            y = labels[p.stem]
            rows.append(dict(frame=p.stem, truth=y["current"]/y["maximum"], **r))
        info.update(worker_peak_rss=child.memory_info().peak_wset, parent_peak_rss=parent.memory_info().peak_wset)
    (folder/"frames.json").write_text(json.dumps(rows,indent=2))
    save(folder,info,rows)


def identity(observer):
    state = observer.detector.get_status()
    if not state["ready_for_observation"]:
        return None
    window = state["active_window"]
    if not window["hwnd"] or not window["pid"]:
        return None
    return window["pid"],window["hwnd"]


def capture(observer, tab):
    initial = identity(observer)
    if not initial:
        return None, "not_foreground"
    held = tab()
    image = observer.capture_game_window()
    if image is None or identity(observer) != initial:
        return None, "focus_changed"
    if image.size != (1920,1080):
        raise ValueError(f"Expected 1920x1080 Deadlock window, received {image.size}")
    if held != tab():
        return None, "tab_changed"
    return (image,initial,held), None


def live(seconds, hz, device):
    from aura.perception.deadlock_observer import DeadlockObserver
    from aura.perception.equipment import tab_down
    observer = DeadlockObserver()
    folder = OUT/("live-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6])
    folder.mkdir(parents=True)
    rows = []
    skips = {}
    print("Saving paired results and 200x300 health crops locally in", folder, flush=True)
    with worker(device) as handles, (folder/"events.jsonl").open("x") as stream:
        info = handles[2]
        child = psutil.Process(info["pid"])
        parent = psutil.Process()
        info.update(seconds=seconds, target_hz=hz, skips=skips)
        pair = last = window = None
        print("Ready. Switch to Deadlock within 90 seconds. Ctrl+C stops.",flush=True)
        deadline = clock()+90
        try:
            while clock() < deadline:
                start = clock()
                utc = datetime.now(timezone.utc).isoformat()
                frame,reason = capture(observer,tab_down)
                captured = clock()
                if frame:
                    image,key,held = frame
                    if pair is None or key != window or start-last > 2:
                        pair = Pair()
                    last,window = start,key
                    result = pair.run(image,handles,start)
                    if identity(observer) != key:
                        reason = "focus_changed"
                if reason:
                    skips[reason] = skips.get(reason,0)+1
                    if reason != "tab_changed":
                        pair = None
                    event = dict(utc=utc,skip=reason)
                else:
                    if not rows:
                        deadline = start+seconds
                        print("Recording both readers. Return here after the timer ends.",flush=True)
                    index = len(rows)
                    crop = f"{index:06}.png"
                    image.crop(BOX).save(folder/crop,compress_level=1)
                    event = dict(utc=utc,frame=index,crop=crop,tab=held,
                                 capture_ms=(captured-start)*1000,cycle_ms=(clock()-start)*1000,**result)
                    rows.append(event)
                stream.write(json.dumps(event,allow_nan=False)+"\n")
                stream.flush()
                time.sleep(max(0,1/hz-(clock()-start)))
        except KeyboardInterrupt:
            print("Stopped early.")
        finally:
            info.update(worker_peak_rss=child.memory_info().peak_wset if child.is_running() else None,
                        parent_peak_rss=parent.memory_info().peak_wset)
            save(folder,info,rows)
    if not rows:
        raise SystemExit("No eligible foreground frames captured.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["benchmark","live"])
    parser.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    parser.add_argument("--seconds",type=int,default=300)
    parser.add_argument("--hz",type=float,default=2)
    args = parser.parse_args()
    if args.mode == "benchmark":
        benchmark(args.device)
    else:
        if not 1 <= args.seconds <= 600 or not .5 <= args.hz <= 5:
            parser.error("Use 1-600 seconds and 0.5-5 Hz")
        live(args.seconds,args.hz,args.device)
