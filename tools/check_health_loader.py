"""Exercise the complete frozen training split on CPU and CUDA if available."""
import argparse
import json
from pathlib import Path
import sys
import torch
from build_health import write

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from aura.perception.learned.health_dataset import health_loader


def check(version):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(43)
    ids, fractions, shapes = [], [], []
    for plain,aug in zip(health_loader(version), health_loader(version,augment=True), strict=True):
        assert plain["sample_id"] == aug["sample_id"]
        assert torch.equal(plain["fraction"],aug["fraction"])
        assert torch.equal(plain["fraction_valid"],aug["fraction_valid"])
        for batch in (plain,aug):
            inputs = batch["image"].to(device)
            assert inputs.shape[1:] == (3,192,128) and inputs.dtype == torch.float32
            assert inputs.isfinite().all() and inputs.min() >= -1 and inputs.max() <= 1
        shapes.append(list(inputs.shape))
        ids.extend(plain["sample_id"])
        fractions.extend(plain["fraction"][plain["fraction_valid"]].tolist())
    assert len(set(ids)) == len(ids) == len(json.loads((version/"train.json").read_bytes()))
    assert all(0<=v<=1 for v in fractions)
    return dict(device=device, samples=len(ids), shapes=shapes, valid_fractions=len(fractions),
                range=[min(fractions),max(fractions)] if fractions else None,version=version.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version",type=Path)
    report = check(parser.parse_args().version)
    write(Path("data/validation/perception")/(report["version"]+"-loader.json"),report)
    print(report)
