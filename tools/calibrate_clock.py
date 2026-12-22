"""Visually transcribed player clock crops. No Seven, Shiv or Bebop training."""
import json
from pathlib import Path
from PIL import Image
from aura.perception.match_clock import tiles


def main():
    root = Path('data/perception')
    sessions = json.loads((root/'splits/expanded-v1.json').read_bytes())['train']
    labels = {0:'009 024 042 101 119 137 154 212 231 248',
              2:'526 543 - 622 642 702 720 739 759 818',
              3:'1934 1952 2010 2030 2050 2109 - - 2208 2228'}
    bank = [[] for _ in range(10)]
    for j,values in labels.items():
        for i,text in enumerate(values.split()):
            if text == '-':
                continue
            with Image.open(root/'raw'/sessions[j]/f'{20*i:06}.webp') as im:
                parts = tiles(im)
            if parts is not None:
                for char,tile in zip(text,parts,strict=True):
                    bank[int(char)].append(tile.astype(int).tolist())
    assert all(bank)
    (root/'clock-v1.json').write_text(json.dumps(bank,separators=(',',':')))


if __name__ == '__main__':
    main()
