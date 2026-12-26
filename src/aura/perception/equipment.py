"""Local, opt-in equipment reader. Never sends input or stores screenshots."""
import ctypes
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def tab_down():
    return bool(ctypes.windll.user32.GetAsyncKeyState(9) & 0x8000)


def feature(image):
    gray = np.asarray(image.convert('L').resize((24,24)),dtype=np.float32)
    gray -= gray.mean()
    return gray.flatten() / max(float(np.linalg.norm(gray)), 1.0)


class Library:
    def __init__(self, root=Path('data/knowledge/assets')):
        records = json.loads((root/'manifest.json').read_bytes())['assets']
        groups = {'hero':{}, 'item':{}}
        for record in records.values():
            kind = record['entity_type']
            if kind not in groups:
                continue
            with Image.open(root/record['local_path']) as image:
                rgba = image.convert('RGBA')
                tile = Image.new('RGB',image.size)
                tile.paste(rgba,mask=rgba.getchannel('A'))
                groups[kind].setdefault(record['entity_name'],[]).append(feature(tile))
        self.banks = {}
        for kind,group in groups.items():
            names = list(group)
            counts = [len(group[name]) for name in names]
            self.banks[kind] = (names,np.stack([v for name in names for v in group[name]]),
                                np.cumsum([0]+counts[:-1]))

    def match(self, image, kind):
        names, bank, starts = self.banks[kind]
        # Collapse multiple portrait styles before measuring the runner-up margin.
        vectors = []
        for scale in ((1.,.86,.73) if kind=='item' else (1.,)):
            size = tuple(max(1,round(n*scale)) for n in image.size)
            if scale==1:
                vectors.append(feature(image))
            else:
                x,y = ((n-m)//2 for n,m in zip(image.size,size))
                vectors.append(feature(image.crop((x,y,x+size[0],y+size[1]))))
        scores = np.maximum.reduceat(cv2.gemm(bank,np.stack(vectors).T,1,None,0).max(axis=1),starts)
        first,second = np.argsort(scores)[-2:][::-1]
        if scores[first] >= .86 and scores[first]-scores[second] >= .06:
            return names[first], round(float(scores[first]),4)


def tile_feature(image, badge):
    # Ignore the tier corner. Active items also have a bottom ribbon and round corners.
    gray = np.asarray(image.convert('L').resize((24,24)), dtype=np.float32)
    patch = gray[2:17 if badge else 22,2:22]
    mask = np.ones_like(patch)
    if badge:
        mask[:7,12:] = 0
        mask[:5,:5] = 0
    else:
        mask[:6,14:] = 0
    values = (patch - (patch*mask).sum()/mask.sum())*mask
    return values.ravel()/max(1.,float(np.linalg.norm(values)))


def label_feature(image):
    # Keep individual letter strokes. Suppress scoreboard tint and background gradients.
    gray = np.asarray(image.convert('L'),dtype=np.float32)
    strokes = gray - cv2.GaussianBlur(gray,(5,5),1.1)
    return strokes.ravel()/max(1.,float(np.linalg.norm(strokes)))


class ShopLibrary:
    """Shop artwork and calibrated printed hero labels, without player names."""
    def __init__(self, layout, root=Path('data/knowledge/shop_tiles')):
        tiles = json.loads((root/'manifest.json').read_bytes())
        self.items = [entry['name'] for entry in tiles]
        self.banks = {False:[], True:[]}
        for entry in tiles:
            path = root/entry['file']
            if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:
                raise ValueError('Shop reference changed: '+entry['name'])
            with Image.open(path) as image:
                for badge,bank in self.banks.items():
                    bank.append(tile_feature(image,badge))
        self.banks = {k:np.stack(v) for k,v in self.banks.items()}
        self.heroes = list(layout['hero_labels'])
        self.labels = np.stack([label_feature(Image.fromarray(np.array(label,dtype='uint8')))
                                for label in layout['hero_labels'].values()])

    @staticmethod
    def nearest(bank, vector, names, threshold, margin):
        scores = np.einsum('ij,j->i',bank,vector)
        first,second = np.argsort(scores)[-2:][::-1]
        if scores[first]>=threshold and scores[first]-scores[second]>=margin:
            return names[first],round(float(scores[first]),4)

    def match(self, image, kind):
        if kind=='hero':
            return self.nearest(self.labels,label_feature(image),self.heroes,.85,.1)
        for badge,bank in self.banks.items():
            hit = self.nearest(bank,tile_feature(image,badge),self.items,.91 if badge else .89,.06)
            if hit:
                return hit


def default_layout():
    return dict(size=[1920,1080], hud=[[26+62*c,946+62*r,80+62*c,1000+62*r]
                 for r in range(2) for c in range(6)], board=[])


class EquipmentReader:
    def __init__(self, player, profile=None, library=None):
        if not player:
            raise ValueError("Equipment recognition requires --player-hero")
        self.player = player
        self.layout = json.loads(Path(profile).read_bytes()) if profile else default_layout()
        if self.layout['board'] and len({r['side'] for r in self.layout['board']})!=2:
            raise ValueError('Scoreboard layout must have exactly two sides')
        self.library = library or (ShopLibrary(self.layout) if 'hero_labels' in self.layout else Library())
        self.clear()

    def clear(self):
        self.previous = None
        self.cache = {}
        self.last = None

    def observe(self, frame, tab, now, frame_id, view=None):
        if frame is None or list(frame.size)!=self.layout['size']:
            self.clear()
            return
        # Do not let spectator frames confirm icons after respawn.
        if view is not None and view not in ('player','shop'):
            self.cache.pop(False,None)
            if not tab:
                self.previous = None
                return
        # Sample the first frame of a changed view immediately. Still require
        # a second, matching sample before publishing anything from that view.
        same_view = self.previous is not None and self.previous[0]==(tab,view)
        if same_view and self.last is not None and now-self.last < (.14 if tab else .45):
            return
        if not same_view and not tab:
            self.cache.pop(False,None)
        self.last = now

        matches = None

        def match(box, kind):
            x,y,r,b = box
            if not (0<=x<r<=frame.width and 0<=y<b<=frame.height):
                raise ValueError('Equipment calibration outside frame')
            return self.library.match(frame.crop(box),kind)

        if tab:
            # Derive sides from the player's matched portrait, never a fixed team colour.
            if not self.layout['board']:
                self.previous = None
                return
            rows = []
            for row in self.layout['board']:
                portrait = match(row['portrait'],'hero')
                if portrait:
                    rows.append((row['side'],portrait[0],row['slots']))
            # An extra header moves the entire grid. Never mix offsets or
            # infer the player's side from an obscured name.
            if not rows and self.layout.get('alternate_header'):
                def shifted(box):
                    x, y, right, bottom = box
                    return x, y + 8, right, bottom + 8
                for row in self.layout['board']:
                    portrait = match(shifted(row['portrait']), 'hero')
                    if portrait:
                        rows.append((row['side'], portrait[0], [shifted(s) for s in row['slots']]))
                if len(rows) < 3:
                    self.previous = None
                    return
            own = [side for side,hero,_ in rows if hero.casefold()==self.player.casefold()]
            if len(own)!=1 or len({hero for _,hero,_ in rows})!=len(rows):
                self.previous = None
                return
            def role(side,hero):
                if hero.casefold()==self.player.casefold():
                    return 'self'
                return 'ally' if side==own[0] else 'enemy'
            groups = [(role(side,hero),hero,slots) for side,hero,slots in rows]
        else:
            groups = [('self',self.player,self.layout['hud'])]
            if view=='shop' and self.layout.get('shop'):
                groups = [('self',self.player,self.layout['shop'])]
            elif view is None and self.layout.get('shop'):
                # The shop shifts inventory upward. Pick one grid, never union both.
                grids = [self.layout['hud'],self.layout['shop']]
                scores = [[match(box,'item') for box in grid] for grid in grids]
                matches = max(scores,key=lambda hits:sum(v[1] for v in hits if v))
        hits = {}
        for relation,hero,slots in groups:
            for slot,box in enumerate(slots):
                found = matches[slot] if matches is not None else match(box,'item')
                if found:
                    name,score = found
                    hits[(relation,hero,slot,name)] = dict(role=relation,hero=hero,item=name,
                        score=score,slot=slot,frame_id=frame_id,source='tab' if tab else 'hud')
        if self.previous:
            mode,when,prior = self.previous
            if mode==(tab,view) and now-when<=1.2:
                confirmed = [value for key,value in hits.items() if key in prior]
                self.cache[tab] = now,confirmed
        self.previous = (tab,view),now,hits

    def snapshot(self, now):
        # Retain the newest player view only, while the scoreboard stays useful after release.
        rows = []
        own = False
        for mode,(timestamp,hits) in sorted(self.cache.items(),key=lambda r:-r[1][0]):
            age = now-timestamp
            if 0<=age<(30 if mode else 4):
                rows.extend(dict(h,age_seconds=round(age,3)) for h in hits if h['role']!='self' or not own)
                own = True
        return rows
