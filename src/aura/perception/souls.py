"""Read only the labelled spendable SOULS line on the English 1080p HUD."""
import json
from pathlib import Path
import cv2
import numpy as np

BOX = (70, 840, 270, 930)


def segment(image):
    if image.size != (1920,1080):
        return None
    rgb = np.asarray(image.crop(BOX).convert("RGB"), dtype=np.int16)
    r,g,b = rgb.transpose(2,0,1)
    ink = ((g>210) & (g-r>38) & (b>155) & (b<g)).astype("uint8")
    boxes = cv2.connectedComponentsWithStats(ink)[2][1:]
    anchors = [(x,y) for x,y,w,h,_ in boxes if 19<=x<=23 and 33<=h<=37 and 16<=w<=20 and min(abs(y-52),abs(y-34))<=1]
    if len(anchors)!=1:
        return None
    _,top = anchors[0]
    digits = sorted((x,y,w,h) for x,y,w,h,_ in boxes
                    if 40<=x<150 and abs(y-top-6)<=2 and 19<=h<=24 and 7<=w<=18)
    if not digits or len(digits)>5 or not 41<=digits[0][0]<=47:
        return None
    tiles = []
    end = None
    for i,(x,y,w,h) in enumerate(digits):
        if end is not None:
            comma = len(digits)-i == 3
            if not (5<=x-end<=13 if comma else 0<=x-end<=5):
                return None
            if comma and ink[top+22:top+32,end:x].sum()<6:
                return None
        end = x+w
        tiles.append(cv2.resize(ink[y:y+h,x:end]*255,(16,22),interpolation=cv2.INTER_AREA))
    # Check the actual SOULS suffix, not item value, net worth or haunted souls.
    gray = cv2.cvtColor(rgb.astype("uint8"),cv2.COLOR_RGB2GRAY)
    return tiles, gray[top+17:top+33,end:end+50]


class SoulsReader:
    def __init__(self, path=Path("data/perception/souls-v1.json")):
        profile = json.loads(Path(path).read_bytes())
        self.tiles = np.asarray(profile["digits"],dtype=np.float32)/255.
        self.label = np.asarray(profile["label"],dtype=np.uint8)
        self.clear()

    def clear(self):
        self.previous = None

    def read(self, image):
        parts = segment(image)
        if not parts:
            return None
        tiles, region = parts
        if any(size < required for size,required in zip(region.shape,self.label.shape)):
            return None
        label = float(cv2.matchTemplate(region,self.label,cv2.TM_CCOEFF_NORMED).max())
        if label < .80:
            return None
        text = ""
        for tile in tiles:
            errors = np.abs(self.tiles-tile.astype(np.float32)/255.).mean((1,2))
            first,second = errors.argsort()[:2]
            if errors[first]>.115 or errors[second]-errors[first]<.05:
                return None
            text += str(first)
        if len(text)>1 and text.startswith("0"):
            return None
        return int(text)

    def observe(self, image, now):
        if image is None:
            self.clear()
            return None
        value = self.read(image)
        previous = self.previous
        # An intervening unreadable frame cannot authorize a purchase. Require a
        # fresh positive match before reusing the previous sample for confirmation.
        if value is None:
            if not previous or not 0 < now-previous[1] <= .35:
                self.clear()
            return None
        self.previous = (value,now)
        if previous and previous[0]==value and 0 < now-previous[1] <= 1.2:
            return value
        return None
