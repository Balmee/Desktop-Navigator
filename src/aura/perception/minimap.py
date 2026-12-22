"""Experimental player-view minimap evidence. Never extrapolate missing icons."""
import cv2
import numpy as np

Y, X = np.mgrid[-15:16, -15:16]
RING = (abs(np.hypot(X,Y)-11.5)<1.6).astype(np.float32)
RING /= RING.sum()


class MapReader:
    def __init__(self):
        self.previous = None

    @staticmethod
    def candidates(image):
        if image is None or image.size != (1920,1080):
            return []
        rgb = np.asarray(image.crop((1500,650,1900,1050)).convert("RGB"),dtype=np.int16)
        def near(region, color):
            return np.max(np.abs(region-np.array(color,dtype=np.int16)),axis=2)<12
        # Require both base icons in the supported orientation. Spectator
        # colours and the expanded Tab layout are not calibrated.
        if (near(rgb[14:48,190:257], [220,77,48]).sum()<750 or
                near(rgb[356:397,145:215], [244,229,207]).sum()<750):
            return []
        mask = near(rgb,[244,65,14]).astype(np.uint8)
        scores = cv2.filter2D(mask,cv2.CV_32F,RING)
        peaks = (scores >= .40) & (scores == cv2.dilate(scores,np.ones((15,15),np.uint8)))
        return [(int(x),int(y)) for y,x in zip(*np.where(peaks))
                if (x-200)**2+(y-205)**2 < 175**2]

    def observe(self, image, now):
        points = self.candidates(image)
        last = self.previous
        self.previous = (points,now) if points else None
        if not last or not 0 < now-last[1] <= .65:
            return []
        areas = set()
        for x,y in points:
            if any((x-u)**2+(y-v)**2 <= 24**2 for u,v in last[0]):
                horizontal = "left" if x < 140 else "right" if x > 260 else "center"
                vertical = "upper" if y < 140 else "lower" if y > 260 else "middle"
                areas.add(vertical+" "+horizontal)
        return sorted(areas)
