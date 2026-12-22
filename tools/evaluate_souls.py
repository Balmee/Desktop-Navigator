"""Evaluate exact spendable values on independent sessions and negative controls."""
import json
from pathlib import Path
from statistics import mean, median
from time import perf_counter
import pytesseract
from PIL import Image
from aura.perception.ocr import configure_tesseract
from aura.perception.souls import SoulsReader, BOX

ROOT = Path("data/perception")
PLAN = json.loads((ROOT/"splits/expanded-v1.json").read_bytes())
CASES = {
    PLAN["test"][0]: [913,1188,1427,1427,1427,1642,1642,2291,2788,3649]+[3867]*13+
    [3916,4461,4461,4461,5318,5318,5318,5318,4789,2218,2218,2218,2218,2287,2414,2472,2472,
     2541]+[2778]*12+[3294,3294,3841,3841,3841,3975,4596,4596,5063,5063],
    "eccf52f164cf4d7388ba11f7a67e34fb": [
        841,841,97,97,453,509,597,641,669,871,871,871,871,921,121,126,
        126,126,126,134,134,144,164,174,174,234,635,879,998,1119,1122,1124,
        1156,1187,1244,1354,1357,1388,1391,1393,1454,1515,1518,1630,1663,1897,1965,2089,
        553,617,620,1023,1028,1089,1151,1162,1167,1172,1177,1192,1217,1232,1374],
}


def baseline(image):
    crop = image.crop(BOX).crop((41,30,151,85)).convert('L').resize((440,220))
    text = pytesseract.image_to_string(crop,config="--psm 7 -c tessedit_char_whitelist=0123456789").strip()
    return int(text) if text.isdigit() else None


def main():
    configure_tesseract()
    reader = SoulsReader()
    rows = []
    cases = [(s,i*5,value) for s,values in CASES.items() for i,value in enumerate(values)]
    cases.extend((PLAN["train"][0],i,None) for i in range(0,232,20))
    cases.extend((PLAN["train"][2],i,None) for i in (40,260))
    for session,i,value in cases:
        with Image.open(ROOT/"raw"/session/f"{i:06}.webp") as image:
            image.load()
            row = dict(session=session,frame=i,reference=value)
            for key,func in (("template",reader.read),("tesseract",baseline)):
                t=perf_counter()
                row[key]=func(image)
                row[key+"_ms"]=(perf_counter()-t)*1000
            rows.append(row)
    summary = {}
    for key in ("template","tesseract"):
        eligible = [r for r in rows if r["reference"] is not None]
        errors = [abs(r[key]-r["reference"]) for r in eligible if r[key] is not None]
        summary[key] = dict(visible=len(eligible),accepted=len(errors),exact=errors.count(0),
            rejected=len(eligible)-len(errors),mae=mean(errors) if errors else None,
            negative_controls=len(rows)-len(eligible),
            false=sum(r[key] is not None and r["reference"] is None for r in rows),
            median_ms=median(r[key+"_ms"] for r in rows))
    print(summary)
    Path("data/validation/perception/souls-v1.json").write_text(json.dumps(dict(summary=summary,rows=rows),indent=2))


if __name__=="__main__":
    main()
