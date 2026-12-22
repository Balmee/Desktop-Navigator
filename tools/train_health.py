"""Train on local frozen crops. Only evaluate test with an explicit flag."""
import argparse
from pathlib import Path
import sys
import torch
from torch.nn import functional as F

from build_health import digest, read, write
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aura.perception.learned.health_dataset import health_loader
from aura.perception.learned.health_net import HealthNet, OutlineHealthNet

ARCHITECTURE = "health-c3"
MODELS = {ARCHITECTURE: HealthNet, "health-c45": OutlineHealthNet}


def batch(version, split, device):
    loader = health_loader(version, split, batch_size=64)
    batches = list(loader)
    return {key: torch.cat([b[key] for b in batches]).to(device)
            for key in ("image", "fraction", "fraction_valid", "visible", "visibility_valid")}


def objective(model, images, target, valid, visible, known):
    logits, presence = model(images)
    mask = model.height[None, :] < target[:, None]
    row_loss = F.binary_cross_entropy_with_logits(logits, mask.float(), reduction="none").mean(1)
    fraction_loss = F.l1_loss(logits.sigmoid().mean(1), target, reduction="none")
    presence_loss = F.binary_cross_entropy_with_logits(presence, visible.float(), reduction="none")
    return ((row_loss + fraction_loss)*valid).sum()/valid.sum().clamp_min(1) + (
        presence_loss*known).sum()/known.sum().clamp_min(1)


@torch.no_grad()
def evaluate(model, data):
    model.eval()
    prediction, confidence = model.predict(data["image"])
    accepted = confidence >= .5
    visible = data["fraction_valid"]
    absent = data["visibility_valid"] & (data["visible"] == 0)
    errors = (prediction - data["fraction"]).abs()*100
    scored = errors[accepted & visible]
    return dict(visible=int(visible.sum()), absent=int(absent.sum()),
                missed=int((visible & ~accepted).sum()), false=int((absent & accepted).sum()),
                mae_pp=float(scored.mean()) if scored.numel() else None,
                max_pp=float(scored.max()) if scored.numel() else None,
                all_visible_mae_pp=float(errors[visible].mean()))


def train(version, run, device, architecture=ARCHITECTURE):
    run.mkdir(parents=True, exist_ok=False)
    train_data = batch(version, "train", device)
    val = batch(version, "val", device) if read(version/"val.json") else None
    if val is None and architecture == ARCHITECTURE:
        raise ValueError("C3 selects a checkpoint using validation data")
    model = MODELS[architecture]().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.003)
    positives = torch.where(train_data["visible"] == 1)[0]
    negatives = torch.where((train_data["visible"] == 0) & train_data["visibility_valid"])[0]
    if not len(positives) or not len(negatives):
        raise ValueError("Training requires visible and absent examples")
    history = []
    best = None
    for epoch in range(1, 61):
        model.train()
        for indices in positives[torch.randperm(len(positives), device=device)].split(32):
            extra = negatives[torch.randint(len(negatives), (8,), device=device)]
            subset = torch.cat([indices, extra])
            x = train_data["image"][subset]
            gain = .95 + .1*torch.rand(len(x), 1, 1, 1, device=device)
            x = ((x+1)*gain-1).clamp(-1, 1)
            loss = objective(model, x, *(train_data[k][subset] for k in
                              ("fraction", "fraction_valid", "visible", "visibility_valid")))
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        metrics = evaluate(model, val) if val is not None else {}
        history.append(dict(epoch=epoch, last_batch_loss=float(loss.detach()), **metrics))
        if val is not None:
            score = (metrics["false"] + metrics["missed"], metrics["all_visible_mae_pp"])
        else:
            score = None
        # Leave each development session out of checkpoint selection for C45.
        if (architecture == ARCHITECTURE and (best is None or score < best)) or (
                architecture != ARCHITECTURE and epoch == 60):
            best = score
            torch.save(dict(weights=model.state_dict(), epoch=epoch,
                            dataset=digest(version/"hashes.json")), run/"best.pt")
    write(run/"history.json", history)
    write(run/"settings.json", dict(architecture=architecture, seed=43, device=str(device), torch=str(torch.__version__),
          parameters=sum(p.numel() for p in model.parameters()), dataset=version.name,
          checkpoint=digest(run/"best.pt")))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--architecture", choices=MODELS, default=ARCHITECTURE)
    parser.add_argument("--test", action="store_true", help="Score a frozen checkpoint without fitting")
    args = parser.parse_args()
    torch.manual_seed(43)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_num_threads(2)
    if not args.test:
        train(args.version, args.run, device, args.architecture)
    checkpoint = args.run/"best.pt"
    settings = read(args.run/"settings.json")
    if settings.get("architecture") != args.architecture:
        raise ValueError("Incompatible model architecture")
    if digest(checkpoint) != settings["checkpoint"]:
        raise ValueError("Checkpoint changed")
    saved = torch.load(checkpoint, weights_only=True, map_location=device)
    if saved["dataset"] != digest(args.version/"hashes.json"):
        raise ValueError("Dataset changed")
    model = MODELS[args.architecture]().to(device)
    model.load_state_dict(saved["weights"])
    split = "test" if args.test else "val"
    if not args.test and not read(args.version/"val.json"):
        print("Fixed-epoch fit complete. No validation split.", checkpoint)
        return
    report = dict(epoch=saved["epoch"], split=split, **evaluate(model, batch(args.version, split, device)))
    write(args.run/(split+".json"), report)
    print(report)


if __name__ == "__main__":
    main()
