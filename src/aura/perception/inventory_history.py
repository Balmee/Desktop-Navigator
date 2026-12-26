"""Match-local equipment evidence. Missing icons cannot prove sales or discounts."""
from aura.knowledge.purchase_plan import components


class InventoryHistory:
    # Never use a historical item as upgrade credit. Only prevent duplicate
    # recommendations while a previously confirmed icon is missing.
    REMEMBER = 180
    TEAM_TTL = 30

    def __init__(self,player,shop):
        self.player = player
        self.parents = {name:components(shop,name) for name in shop}
        self.clear()

    def clear(self):
        self.seen = {}
        self.board = {}
        self.clock = None

    def update(self,rows,now,view,seconds=None):
        if view == 'unavailable':
            self.clear()
            return [],{}
        if seconds is not None:
            if self.clock is not None and seconds < self.clock-60:
                self.clear()
            self.clock = seconds
        self.seen = {n:t for n,t in self.seen.items() if 0 <= now-t < self.REMEMBER}
        self.board = {k:v for k,v in self.board.items() if 0 <= now-v[0] < self.TEAM_TTL}
        own = {}
        ignored = 0
        for row in rows:
            tab = row.get('source')=='tab'
            age = row.get('age_seconds',-1)
            name = row.get('item')
            hero = row.get('hero')
            role = row.get('role')
            if (name not in self.parents or not hero or row.get('score',0)<.86 or
                    not 0<=age<(self.TEAM_TTL if tab else 4)):
                continue
            stamp = now-age
            if role=='self' and hero==self.player:
                if not tab and (row.get('source')!='hud' or view not in ('player','shop')):
                    ignored += 1
                    continue
                own[name] = row
            elif tab and role in ('ally','enemy') and hero!=self.player:
                # Replace a changed slot, upgrade, move or side assignment.
                slot = row.get('slot',name)
                for key,(ts,old) in list(self.board.items()):
                    if key[0]!=hero:
                        continue
                    if (old['role']!=role or old['item']==name or
                            old['item'] in self.parents[name] or key[1]==slot):
                        del self.board[key]
                self.board[hero,slot] = stamp,row

        # Old reports may contain a spectator inventory labelled as self.
        # Reject exact multi-item swaps matching a teammate even with a visible bar.
        others = {}
        for _,row in self.board.values():
            others.setdefault(row['hero'],set()).add(row['item'])
        if (len(own)>=3 and all(r['source']=='hud' for r in own.values()) and
                any(set(own)==names for names in others.values())):
            ignored += len(own)
            own.clear()
        consumed = {part for n in own for part in self.parents[n]}
        for part in consumed:
            self.seen.pop(part,None)
            own.pop(part,None)
        for name,row in own.items():
            self.seen[name] = now-row['age_seconds']
        prior = {name:round(now-ts,2) for name,ts in self.seen.items() if name not in own}
        visible = list(own.values())
        visible.extend(dict(row,age_seconds=round(now-ts,3)) for ts,row in self.board.values())
        return visible,dict(view=view,player=self.player,previous_items=prior,ignored_hud=ignored)

