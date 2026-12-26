"""Identify supported 1080p HUD layouts before attributing any item to the player."""
import json
from pathlib import Path

import cv2
import numpy as np


class ViewDetector:
    def __init__(self,path=Path('data/perception/view-markers.json')):
        self.markers = []
        for name,m in json.loads(Path(path).read_bytes()).items():
            w,h = m['size']
            marker = np.array(m['pixels'],dtype=np.uint8).reshape(h,w)
            self.markers.append((name,m['box'],(w,h),marker))

    def classify(self,frame,health_detected,tab=False):
        if frame is None:
            return 'unavailable'
        if frame.size != (1920,1080):
            return 'unknown'
        # Spectating and death override a visible health bar. A verified Tab
        # portrait can still identify the player independently of the camera.
        for name,box,size,marker in self.markers:
            region = np.asarray(frame.crop(box).convert('L').resize(size))
            if cv2.matchTemplate(region,marker,cv2.TM_CCOEFF_NORMED)[0,0] >= .78:
                return name
        if tab:
            return 'scoreboard'
        return 'player' if health_detected else 'unknown'

