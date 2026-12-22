"""Rebuild from visually read Abrams crops only."""
from pathlib import Path
import json
from PIL import Image
from aura.perception.souls import segment

root = Path("data/perception")
sessions = json.loads((root/"splits/expanded-v1.json").read_bytes())["train"]
bank = {}
for j,i,text in [(2,0,"976"),(2,20,"1416"),(2,60,"263"),(2,80,"356"),(2,240,"3097"),(2,180,"1748")]:
    with Image.open(root/"raw"/sessions[j]/f"{i:06}.webp") as im:
        tiles,region = segment(im)
    for char,tile in zip(text,tiles,strict=True):
        bank.setdefault(char,tile.tolist())
    if not i:
        label = region[1:14,5:44].tolist()
(root/"souls-v1.json").write_text(json.dumps(dict(label=label,digits=[bank[str(i)] for i in range(10)])))
