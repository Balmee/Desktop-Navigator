"""Offline HUD crops. Unknown labels always carry an explicit loss mask."""
import hashlib
import json
from pathlib import Path

from PIL import Image
import torch
from torch.utils.data import DataLoader, Dataset
from torchvision.transforms import functional as TF


class HealthDataset(Dataset):
    def __init__(self, version, split="train", augment=False):
        if split not in ("train","val","test") or (augment and split != "train"):
            raise ValueError("Augmentation is training-only")
        self.folder = Path(version)
        self.augment = augment
        hashes = json.loads((self.folder/"hashes.json").read_bytes())
        manifest = split+".json"
        data = (self.folder/manifest).read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[manifest]:
            raise ValueError("Manifest hash mismatch")
        self.rows = json.loads(data)
        for row in self.rows:
            if row["split"] != split or row["crop_sha256"] != hashes[row["crop"]]:
                raise ValueError("Manifest contains inconsistent crop")
            if hashlib.sha256((self.folder/row["crop"]).read_bytes()).hexdigest() != row["crop_sha256"]:
                raise ValueError("Crop hash mismatch: "+row["crop"])

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        with Image.open(self.folder/row["crop"]) as image:
            pixels = TF.to_tensor(image.convert("RGB"))
        if self.augment:
            pixels = TF.adjust_brightness(pixels, 0.95 + torch.rand(()).item()*.10)
        return dict(image=pixels.mul(2).sub(1),
                    fraction=torch.tensor(row["fraction"] or 0.,dtype=torch.float32),
                    fraction_valid=row["fraction"] is not None,
                    visible=float(row["state"]=="visible"),
                    visibility_valid=row["state"] in ("visible","absent"),
                    sample_id=row["session"]+"/"+row["frame"])


def health_loader(version, split="train", batch_size=8, seed=43, augment=False):
    data = HealthDataset(version,split,augment)
    if not len(data):
        raise ValueError(f"No {split} samples. Collect an independent session.")
    return DataLoader(data,batch_size=batch_size,shuffle=split=="train",
                      generator=torch.Generator().manual_seed(seed),num_workers=0)
