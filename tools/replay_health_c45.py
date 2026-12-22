"""Offline replay only. Never accesses the desktop, microphone or live coach."""
import argparse
from datetime import datetime
from pathlib import Path

from PIL import Image
import torch
from torchvision.transforms.functional import to_tensor
from review_health_c45 import ROOT, OUT, HealthSequence, load_model, read, write, score


@torch.inference_mode()
def replay(folder):
    torch.set_num_threads(2)
    if folder.name in read(ROOT/"health_exclusions.json"):
        raise ValueError("Excluded spectator recording")
    model = load_model("health-c45", ROOT/"versions/health-c45")
    guard = HealthSequence()
    rows = []
    last = None
    for i, path in enumerate(sorted(folder.glob("*.webp"))):
        meta = read(path.with_suffix(".json"))
        if (meta["session"] != folder.name or meta["source"] != "foreground_deadlock"
                or meta["frame"] != i or meta["image"] != path.name):
            raise ValueError("Mismatched frame metadata")
        stamp = datetime.fromisoformat(meta["utc"]).timestamp()
        if last is not None and (stamp <= last or stamp-last > 2):
            guard = HealthSequence()
        last = stamp
        with Image.open(path) as image:
            if image.size != (1920, 1080):
                raise ValueError("Requires 1080p")
            crop = image.convert("RGB").crop((400,640,600,940)).resize((128,192),Image.Resampling.LANCZOS)
            p, c = model.predict(to_tensor(crop)[None]*2-1)
        rows.append(dict(frame=path.stem, confidence=float(c.item()),
                         prediction=guard.update(p.item(), c.item())))
    if not rows:
        raise ValueError("Empty session")
    report = dict(session=folder.name, frames=rows)
    target = OUT/("health-c45-"+folder.name+".json")
    write(target, report)
    print(target, len(rows))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    replay(parser.parse_args().folder)
