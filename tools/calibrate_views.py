"""Build small English HUD marker templates from the local 1080p recordings."""
import json
from pathlib import Path
from PIL import Image


def main():
    root = Path('data/perception')
    cases = {
        'spectator': ('38c1',130,[1698,18,1812,40]),
        'dead': ('852e',35,[818,803,967,841]),
        'shop': ('38c1',43,[13,1035,68,1067]),
    }
    templates = {}
    for label,(prefix,number,box) in cases.items():
        folder, = (root/'raw').glob(prefix+'*')
        with Image.open(folder/f'{number:06}.webp') as img:
            patch = img.crop(box).convert('L')
            tiny = patch.resize((patch.width//2,patch.height//2))
            templates[label] = dict(box=box,pixels=list(tiny.tobytes()),size=tiny.size)
    (root/'view-markers.json').write_text(json.dumps(templates,separators=(',',':')))


if __name__=='__main__':
    main()
