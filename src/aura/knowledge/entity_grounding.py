"""Read-only canonical identity grounding; fuzzy candidates never become facts."""
from dataclasses import dataclass, asdict, replace
from difflib import SequenceMatcher
from pathlib import Path
import sqlite3
from .context_evidence import ContextFact


def norm(text):
    return ''.join(c for c in text.casefold() if c.isalnum())

@dataclass(frozen=True)
class Entity:
    kind: str
    id: int | str
    name: str
    owners: tuple = ()

@dataclass(frozen=True)
class Resolution:
    original: str
    kind: str
    status: str
    entity: Entity | None = None
    candidates: tuple = ()
    def to_dict(self):
        return asdict(self)

class EntityResolver:
    def __init__(self, database_path, threshold=.75):
        if not 0 < threshold <= 1: raise ValueError('Invalid threshold')
        self.threshold = threshold
        self.rows = {k: [] for k in ('hero','item','ability','objective')}
        uri = Path(database_path).resolve().as_uri() + '?mode=ro'
        from contextlib import closing
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            for kind, sql in [('hero','SELECT id,name,class_name FROM heroes'),('item','SELECT id,name,class_name FROM items WHERE shop_eligible=1'),('ability',"SELECT DISTINCT i.id,i.name,i.class_name FROM items i JOIN hero_abilities a ON a.ability_id=i.id")]:
                for id_, name, cls in db.execute(sql):
                    if not name or not norm(name): continue
                    owners = tuple(db.execute('SELECT DISTINCT h.id,h.name FROM heroes h JOIN hero_abilities a ON h.id=a.hero_id WHERE a.ability_id=? ORDER BY h.id',(id_,))) if kind=='ability' else ()
                    self.rows[kind].append((Entity(kind,id_,name,owners),(name,cls)))
        for name in ('Mid Boss','Soul Urn','Patron','Walker','Guardian','Shrine'):
            self.rows['objective'].append((Entity('objective',norm(name),name),(name,)))

    def resolve(self, text, kind, *, owner_id=None):
        if kind not in self.rows or not isinstance(text,str) or not norm(text) or len(text)>200: raise ValueError('Invalid entity query')
        rows = [(e,a) for e,a in self.rows[kind] if owner_id is None or (kind=='ability' and any(i==owner_id for i,n in e.owners))]
        exact = [e for e,a in rows if any(norm(x)==norm(text) for x in a if x)]
        if len(exact)==1:
            return Resolution(text,kind,'exact' if text==exact[0].name else 'normalised',exact[0])
        if exact: return Resolution(text,kind,'ambiguous',candidates=tuple(exact))
        scored = sorted(((SequenceMatcher(None,norm(text),norm(e.name),autojunk=False).ratio(),e) for e,a in rows),key=lambda x:(-x[0],str(x[1].id)))
        candidates=tuple(e for s,e in scored if s>=self.threshold)[:5]
        return Resolution(text,kind,'candidate' if candidates else 'unknown',candidates=candidates)

    def ground_fact(self, fact: ContextFact):
        mapping={'player_hero':'hero','opponent_heroes':'hero','owned_items':'item','objective':'objective'}
        if fact.field not in mapping: return fact, ()
        multiple=isinstance(fact.value,tuple)
        results=tuple(self.resolve(v,mapping[fact.field]) for v in (fact.value if multiple else (fact.value,)))
        if any(r.entity is None for r in results): return None, results
        values=tuple(r.entity.name for r in results)
        return replace(fact,value=values if multiple else values[0]),results
