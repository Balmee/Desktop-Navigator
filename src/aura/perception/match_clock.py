"""Conservative 1080p match clock reader. Never extrapolate through capture gaps."""
import json
from pathlib import Path
import numpy as np


def tiles(image):
    if image is None or image.size != (1920,1080):
        return None
    rgb = np.asarray(image.crop((935,19,985,28)).convert('RGB'), dtype=np.int16)
    mask = np.max(abs(rgb - [200,185,163]), axis=2) < 42
    def colon(x):
        return (mask[2:5,x:x+2].sum() >= 4 and mask[7:,x:x+2].sum() >= 3
                and mask[:2,x:x+2].sum() == 0 and mask[5:7,x:x+2].sum() <= 1)
    if colon(20) == colon(24):
        return None
    centers = (14,27,36) if colon(20) else (9,18,31,40)
    return np.stack([mask[:,x-4:x+5] for x in centers])


class MatchClock:
    def __init__(self, path=Path('data/perception/clock-v1.json')):
        bank = json.loads(Path(path).read_bytes())
        self.samples = np.array([tile for digit in bank for tile in digit],dtype=bool)
        self.labels = np.repeat(np.arange(10),[len(digit) for digit in bank])
        self.previous = None

    def read(self,image):
        parts = tiles(image)
        if parts is None:
            return None
        digits = []
        for tile in parts:
            distance = (self.samples != tile).sum(axis=(1,2))
            errors = np.full(10,82)
            np.minimum.at(errors,self.labels,distance)
            a,b = errors.argsort()[:2]
            if errors[a] > 12 or errors[b]-errors[a] < 3:
                return None
            digits.append(int(a))
        if digits[-2] > 5 or (len(digits)==4 and digits[0]==0):
            return None
        return int(''.join(map(str,digits[:-2])))*60 + digits[-2]*10 + digits[-1]

    def observe(self,image,now):
        value = self.read(image)
        last = self.previous
        self.previous = (value,now) if value is not None else None
        if last and value is not None and 0 < now-last[1] <= 1.2 and 0 <= value-last[0] <= 1:
            return value
        return None
