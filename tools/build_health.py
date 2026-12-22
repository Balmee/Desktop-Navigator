"""Build immutable, session-disjoint health datasets from reviewed frame labels."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = Path("data/perception")
SIZE = (128, 192)
SPLITS = ("train", "val", "test")
STATES = ("visible", "absent", "obscured", "unknown")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf8")


def read(path):
    return json.loads(path.read_bytes())


def identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Invalid session or version name")
    return value


def region(size, roi):
    x, y, right, bottom = roi
    if not (0 <= x < right <= 1 and 0 <= y < bottom <= 1):
        raise ValueError("ROI must be normalized [left, top, right, bottom]")
    box = tuple(round(v * n) for v,n in zip(roi, size * 2))
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("Empty crop")
    return box


def validate(label):
    state, current, maximum = (label[k] for k in ("state","current","maximum"))
    if state not in STATES or not label.get("reviewer","").strip():
        raise ValueError("A state and reviewer are required")
    if current is None and maximum is None:
        return None
    if (state != "visible" or type(current) is not int or type(maximum) is not int
            or not 0 <= current <= maximum or maximum == 0):
        raise ValueError("Provide valid current/max for visible HUD or leave both blank")
    return current / maximum


def dhash(image):
    # Horizontal gradient fingerprint for review, never a label.
    values = image.convert("L").resize((9, 8)).tobytes()
    return sum((values[i] > values[i+1]) << i for i in range(72) if i % 9 != 8)


def grid(rows, folder):
    cols = min(7,len(rows))
    grid = Image.new("RGB",(cols*150, ((len(rows)+cols-1)//cols)*244),"#101923")
    draw = ImageDraw.Draw(grid)
    font = ImageFont.load_default(size=14)
    for i,row in enumerate(rows):
        x,y = i%cols*150, i//cols*244
        with Image.open(folder/row["crop"]) as crop:
            grid.paste(crop,(x+11,y+6))
        value = row["fraction"]
        caption = row["state"] if value is None else f"{row['current']}/{row['maximum']}   {value:.1%}"
        draw.text((x+11,y+202),row["frame"]+"  "+row["split"],font=font,fill="#99aec3")
        draw.text((x+11,y+220),caption,font=font,fill="#75ebce")
    return grid


def build(root, version, plan, *, reviewed_only=False):
    parent = root/"versions"
    destination = parent/identifier(version)
    if destination.exists():
        raise FileExistsError("Use a new version. Frozen builds cannot be overwritten.")
    parent.mkdir(parents=True,exist_ok=True)
    exclusions = root / "health_exclusions.json"
    excluded = {key.casefold() for key in read(exclusions)} if exclusions.exists() else set()
    rows, seen, near, duplicates, session_ids = [], {}, [], [], set()
    if set(plan) != set(SPLITS):
        raise ValueError("Plan requires train, val and test session lists")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        folder = Path(tmp)/"build"
        for split in SPLITS:
            for session in sorted(plan[split]):
                key = identifier(session).casefold()
                if key in excluded:
                    raise ValueError(f"Excluded health recording {session}")
                if key in session_ids:
                    raise ValueError("A session cannot appear twice")
                session_ids.add(key)
                raw = root/"raw"/session
                labels = read(root/"annotations"/(session+".json"))
                files = sorted(raw.glob("*.webp"))
                if reviewed_only:
                    files = [p for p in files if p.stem in labels["frames"]]
                if (not files or labels["session"] != session or
                        set(labels["frames"]) != {p.stem for p in files}):
                    raise ValueError(f"Missing or extra labels in {session}")
                write(folder/"annotations"/(session+".json"),labels)
                previous = None
                for path in files:
                    frame = path.stem
                    label = labels["frames"][frame]
                    fraction = validate(label)
                    meta = read(path.with_suffix(".json"))
                    sha = digest(path)
                    if (sha != label["sha256"] or meta["image"] != path.name
                            or meta["session"] != session or int(frame) != meta["frame"]
                            or meta["source"] != "foreground_deadlock"):
                        raise ValueError(f"Source mismatch: {path}")
                    with Image.open(path) as im:
                        if list(im.size) != labels["size"] or im.size != (meta["width"],meta["height"]):
                            raise ValueError("Resolution changed. Recalibrate the session.")
                        rgb = im.convert("RGB")
                        crop = rgb.crop(region(rgb.size, labels["roi"])).resize(SIZE,Image.Resampling.LANCZOS)
                        fingerprint = dhash(rgb)
                    uid = session+"/"+frame
                    if previous and int(frame) == int(previous[0].split("/")[-1])+1 and (previous[1]^fingerprint).bit_count() <= 3:
                        near.append([previous[0],uid])
                    previous = uid,fingerprint
                    signature = (label["state"],fraction)
                    matches = []
                    for kind,image in (("frame",rgb),("crop",crop)):
                        code = kind,hashlib.sha256(image.tobytes()).hexdigest()
                        if code in seen:
                            other,group,target = seen[code]
                            if group != split or target != signature:
                                raise ValueError(f"Duplicate across splits or inconsistent labels: {uid}, {other}")
                            matches.append([uid,other,kind])
                        else:
                            seen[code] = uid,split,signature
                    if matches:
                        duplicates.extend(matches)
                        continue
                    out = folder/"crops"/session/(frame+".png")
                    out.parent.mkdir(parents=True,exist_ok=True)
                    crop.save(out)
                    rows.append(dict(session=session, frame=frame, split=split, source_sha256=sha,
                                     crop=out.relative_to(folder).as_posix(), crop_sha256=digest(out),
                                     fraction=fraction, **{k:label[k] for k in ("state","current","maximum")}))
        if not rows:
            raise ValueError("Empty dataset")
        write(folder/"plan.json",plan)
        for split in SPLITS:
            write(folder/(split+".json"),[r for r in rows if r["split"]==split])
        for start in range(0,len(rows),42):
            grid(rows[start:start+42],folder).save(folder/f"review-{start//42:03}.png")
        write(folder/"summary.json",dict(size=SIZE, resampling="RGB Lanczos", states=Counter(r["state"] for r in rows),
              samples=len(rows), split_counts={s:sum(r["split"]==s for r in rows) for s in SPLITS},
              health_bins=Counter("unknown" if r["fraction"] is None else "full" if r["fraction"]==1 else
                                  "low" if r["fraction"]<=.2 else "partial" for r in rows),
              adjacent_similar=near, duplicates=duplicates))
        write(folder/"hashes.json",{p.relative_to(folder).as_posix():digest(p)
                                   for p in sorted(folder.rglob("*")) if p.is_file()})
        folder.rename(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("plan",type=Path)
    parser.add_argument("--reviewed-only", action="store_true", help="Build only annotated frames in partially reviewed sessions")
    args = parser.parse_args()
    print(build(ROOT,args.version,read(args.plan),reviewed_only=args.reviewed_only))

