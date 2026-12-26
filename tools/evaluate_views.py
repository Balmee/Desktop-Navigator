"""Check dashboard markers on manually reviewed local 1080p frames."""
from pathlib import Path
from PIL import Image
import json
from collections import Counter
from aura.perception.view_state import ViewDetector


def main():
    reader = ViewDetector()
    # Excludes marker sources Haze 43/130 and Abrams 35. Adjacent video
    # frames are correlated. This is a regression set, not a new live test.
    cases = {
        'player':[('eccf',0),('533c',11),('38c1',0),('852e',0)],
        'shop':[('38c1',25),('38c1',152),('38c1',262),('852e',261),('533c',42)],
        'dead':[('852e',250),('38c1',98),('9982',195)],
        'spectator':[('38c1',104),('38c1',110),('38c1',117),('38c1',125),
                     ('38c1',142),('852e',42)],
        'scoreboard':[('533c',16)],
    }
    results = []
    for expected,frames in cases.items():
        for prefix,i in frames:
            folder, = Path('data/perception/raw').glob(prefix+'*')
            with Image.open(folder/f'{i:06}.webp') as frame:
                # Supply a positive health signal even for spectator/death to
                # check the explicit markers override a false health reading.
                label = reader.classify(frame,True,expected=='scoreboard')
            results.append(dict(session=folder.name,frame=i,expected=expected,actual=label))
    counts = Counter(r['actual'] for r in results)
    errors = [r for r in results if r['expected']!=r['actual']]
    out = Path('data/validation/perception/e1')
    out.mkdir(exist_ok=True,parents=True)
    (out/'marker-check.json').write_text(json.dumps(dict(counts=counts,errors=errors,rows=results),indent=2))
    print(counts,errors)
    if errors:
        raise SystemExit(1)


if __name__=='__main__':
    main()
