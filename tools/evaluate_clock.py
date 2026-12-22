"""Sampled single-frame evaluation on sessions outside clock calibration."""
import json
from pathlib import Path
from PIL import Image
from aura.perception.match_clock import MatchClock


def main():
    root = Path('data/perception')
    split = json.loads((root/'splits/expanded-v1.json').read_bytes())
    samples = {
        split['val'][-1]: '2347 2406 2426 2446 2507 2527 2546 2605 2624 2643 2703 2721 2739 2759 2819',
        split['test'][0]: '1701 1721 1741 1752 1752 1801 1810 1830 1849 1907 1925 1944 2004 2023 2042',
        'eccf52f164cf4d7388ba11f7a67e34fb': '208 224 243 302 320 340 400 419 438 456 513 532 551 609 629',
    }
    reader = MatchClock()
    rows = []
    for session,values in samples.items():
        for i,text in enumerate(values.split()):
            with Image.open(root/'raw'/session/f'{i*20:06}.webp') as im:
                seconds = reader.read(im)
            rows.append(dict(session=session,frame=i*20,seconds=seconds,
                             reference=int(text[:-2])*60+int(text[-2:])))
    summary = dict(samples=len(rows),accepted=sum(r['seconds'] is not None for r in rows),
                   correct=sum(r['seconds']==r['reference'] for r in rows))
    print(summary)
    Path('data/validation/perception/clock-v1.json').write_text(
        json.dumps(dict(summary=summary,rows=rows),indent=2))


if __name__ == '__main__':
    main()
