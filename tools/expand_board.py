"""Build v2 for independent evaluation and optionally v3 after the test."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from aura.perception.equipment import ShopLibrary


def build(root, post_test=False):
    plan = json.loads((root / "splits/expanded-v1.json").read_bytes())
    layout = json.loads((root / "board-v1.json").read_bytes())
    labels = layout["hero_labels"]
    sources = [
        (plan["train"][2], 204, "Vyper|Yamato|Rat King|Grey Talon|Abrams|Dynamo|Infernus|Mo & Krill|Silver|Kelvin|Wraith|Seven"),
        (plan["train"][3], 70, "Haze|Holliday|Grey Talon|Shiv|Infernus|Violet|Paradox|Silver|Solomon|Apollo|Calico|Vyper"),
        (plan["val"][0], 129, "Rem|Calico|Wraith|Bebop|Haze|Warden|Seven|Ivy|Paradox|Graves|Victor|Shiv"),
    ]
    if post_test:
        sources.append((plan["test"][0], 109, "Ivy|Lady Geist|Graves|Silver|Shiv|Viscous|McGinnis|Rat King|The Doorman|Seven|Grey Talon|Mina"))
        layout["alternate_header"] = True
    layout["label_sources"] = {}
    for session, frame, names in sources:
        if not post_test and session in plan["test"]:
            raise ValueError("Test data cannot be used for calibration")
        with Image.open(root / "raw" / session / f"{frame:06}.webp") as image:
            for hero, column in zip(names.split("|"), layout["board"], strict=True):
                if hero not in labels:
                    labels[hero] = np.asarray(image.crop(column["portrait"]).convert("L")).tolist()
                    layout["label_sources"][hero] = [session, frame]
    library = ShopLibrary(layout)
    for session, frame, names in sources:
        with Image.open(root / "raw" / session / f"{frame:06}.webp") as image:
            for hero, column in zip(names.split("|"), layout["board"], strict=True):
                hit = library.match(image.crop(column["portrait"]), "hero")
                if not hit or hit[0] != hero:
                    raise ValueError((session, hero, hit))
    (root / ("board-v3.json" if post_test else "board-v2.json")).write_text(json.dumps(layout))
    print(len(labels), "heroes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--post-test", action="store_true", help="Include Shiv for calibration only")
    build(Path("data/perception"), parser.parse_args().post_test)
