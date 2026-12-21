"""Score archived 4.4B.5 replays against provisional visual references."""
from collections import Counter
from pathlib import Path
from statistics import mean
import json

root = Path("data/perception")
out = Path("data/validation/perception/expanded-v1")


def read(path):
    return json.loads(path.read_bytes())


def replay(kind, stamp):
    return read(out.parent / f"{kind}-20261221-{stamp}.json")


def health():
    report = {}
    samples = [read(out / f"{name}-reference.json") for name in ("white", "extra")]
    excluded = read(root / "health_exclusions.json")
    for hero, stamp in zip(("Infernus", "Abrams", "Haze"), ("163853", "163914", "163934")):
        rows = replay("baseline", stamp)
        session = Path(rows[0]["image"]).parent.name
        assert session not in excluded
        labels = {**samples[0][session], **samples[1][session]}
        errors, missed, false = {}, [], []
        for i, hp in labels.items():
            row = rows[int(i)]
            assert Path(row["image"]).stem == i.zfill(6)
            if hp and row["detected"]:
                errors[i] = abs(hp[0]/hp[1] - row["fraction"]) * 100
            elif hp:
                missed.append(i)
            elif row["detected"]:
                false.append(i)
        report[hero] = dict(session=session, frames=len(rows), detected=sum(r["detected"] for r in rows),
                            withheld=[i for i,r in enumerate(rows) if "settle" in str(r["reason"])],
                            samples=len(labels), scored=len(errors), missed=missed, false=false,
                            mae_pp=mean(errors.values()), max_pp=max(errors.values()), errors=errors)
    return report


def inventory():
    rows = replay("equipment", "163546")["frames"]
    hud = read(out / "visual-checks.json")["hud"]
    expected, actual = set(), set()
    for i in (4,14,44,74,114,164,194,224,254,294):
        assert not rows[i]["tab"]
        slots = [0,1,2,3,9,6,7,8] if i < 44 else [0,1,2,3,4,6,7,8,9]
        items = hud["37" if i < 44 else "150"]
        expected.update((i,s,n,"self","Seven") for s,n in zip(slots,items,strict=True))
        actual.update((i,x["slot"],x["item"],x["role"],x["hero"]) for x in rows[i]["detections"])
    return dict(expected=len(expected), correct=len(expected & actual),
                missing=sorted(expected-actual), unexpected=sorted(actual-expected))


def board(stamp, player, frame, reference):
    data = replay("equipment", stamp)
    assert data["player"] == player
    rows = data["frames"]
    names = list(reference)
    def role(hero):
        if hero == player:
            return "self"
        return "ally" if names.index(hero)//6 == names.index(player)//6 else "enemy"
    expected = {(role(h), h, i, name) for h, items in reference.items() for i, name in enumerate(items)}
    tabs = [r for r in rows if r["tab"]]
    counts = Counter(len({x["hero"] for x in r["detections"]}) for r in tabs)
    wrong = [(r["frame"], x["hero"]) for r in tabs for x in r["detections"]
             if x["hero"] not in names or x["role"] != role(x["hero"])]
    result = dict(session=data["session"], frame=frame, heroes_with_items=dict(counts), wrong_roles=wrong,
                  expected=len(expected))
    for key in ("detections", "confirmed"):
        actual = {(x["role"],x["hero"],x["slot"],x["item"]) for x in rows[frame][key]
                  if x["source"] == "tab" and x["frame_id"] == frame}
        result[key] = dict(correct=len(actual & expected), unexpected=sorted(actual-expected),
                           missing=sorted(expected-actual))
    return result


if __name__ == "__main__":
    seven = read(out / "visual-checks.json")["board150"]
    shiv = read(out / "shiv-reference.json")
    # Rechecked active icons against full-size shop artwork in disputed.png.
    seven["Shiv"][8] = shiv["Shiv"][8] = "Decay"
    shiv["Viscous"][2] = "Cursed Relic"
    shiv["Lady Geist"][5] = "Enchanter's Emblem"
    results = dict(health=health(), development=board("163404","Seven",150,seven),
                   held_out=board("163415","Shiv",109,shiv),
                   calibrated_seven=board("163546","Seven",150,seven),
                   calibrated_shiv=board("163559","Shiv",109,shiv),
                   calibrated_haze=board("163610","Haze",104,read(out / "haze-reference.json")),
                   calibrated_abrams=board("163620","Abrams",205,read(out / "abrams-reference.json")))
    results["observed_inventory"] = inventory()
    (out / "review.json").write_text(json.dumps(results,indent=2))
    for key, row in results.items():
        if "detections" in row:
            print(key, row["expected"], row["detections"]["correct"], row["confirmed"]["correct"],
                  row["detections"]["unexpected"], len(row["wrong_roles"]))
