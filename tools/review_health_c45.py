"""Compare the frozen C3 reader and session-held-out C45 fits on aligned frames."""
from pathlib import Path
from statistics import mean
import torch

from train_health import batch, read, write, digest, MODELS
from aura.perception.learned.health_net import HealthSequence

ROOT = Path("data/perception")
OUT = Path("data/validation/perception")


def score(rows, predictions):
    errors, missed, false = [], [], []
    for row, prediction in zip(rows, predictions, strict=True):
        if row["state"] == "absent":
            if prediction is not None:
                false.append(row["frame"])
        elif row["fraction"] is not None:
            if prediction is None:
                missed.append(row["frame"])
            else:
                errors.append(100*abs(row["fraction"]-prediction))
    return dict(scored=len(errors), false=false, missed=missed,
                mae_pp=mean(errors) if errors else None, max_pp=max(errors, default=None))


def load_model(name, version):
    run = ROOT/"models"/name
    config = read(run/"settings.json")
    if digest(run/"best.pt") != config["checkpoint"]:
        raise ValueError("Checkpoint changed")
    saved = torch.load(run/"best.pt", map_location="cpu", weights_only=True)
    if saved["dataset"] != digest(version/"hashes.json"):
        raise ValueError("Dataset mismatch")
    model = MODELS[config["architecture"]]()
    model.load_state_dict(saved["weights"])
    return model.eval()


@torch.inference_mode()
def compare():
    torch.set_num_threads(2)
    previous = load_model("health-c3", ROOT/"versions/health-c1")
    report = {}
    combined = []
    for fold, hero, stamp in [(2,"Abrams","163914"), (3,"Haze","163934")]:
        version = ROOT/"versions"/f"health-c45-{fold}"
        model = load_model(f"edge-{fold}", version)
        rows = read(version/"val.json")
        plan = read(version/"plan.json")
        if len(plan["val"]) != 1 or set(plan["train"]) & set(plan["val"]):
            raise ValueError("Expected one separate validation session")
        baseline = read(OUT/f"baseline-20261221-{stamp}.json")
        results = []
        images = batch(version, "val", "cpu")["image"]
        old, old_conf = previous.predict(images)
        new, new_conf = model.predict(images)
        guard = HealthSequence()
        for i,(row,classic) in enumerate(zip(rows,baseline,strict=True)):
            path = Path(classic["image"])
            if (row["session"] != plan["val"][0] or path.parent.name != row["session"]
                    or path.stem != row["frame"] or int(row["frame"]) != i):
                raise ValueError("Frame alignment mismatch")
            predictions = dict(c3=float(old[i]) if old_conf[i]>=.5 else None,
                               c45=float(new[i]) if new_conf[i]>=.5 else None,
                               guarded=guard.update(float(new[i]), float(new_conf[i])),
                               classical=classic["fraction"])
            results.append(dict(frame=row["frame"], session=row["session"], state=row["state"],
                                fraction=row["fraction"], **predictions))
        combined.extend(results)
        report[hero] = results
    write(OUT/"health-c45-frames.json", combined)
    report["combined"] = combined
    summary = {}
    for key, rows in report.items():
        group = {name:score(rows,[r[name] for r in rows]) for name in predictions}
        common = [r for r in rows if r["fraction"] is not None and all(r[n] is not None for n in predictions)]
        group["common_frames"] = len(common)
        group["common_mae_pp"] = {n:score(common,[r[n] for r in common])["mae_pp"] for n in predictions}
        group["absent"] = sum(r["state"]=="absent" for r in rows)
        summary[key] = group
    write(OUT/"health-c45-review.json", summary)
    print(summary["combined"])


if __name__ == "__main__":
    compare()
