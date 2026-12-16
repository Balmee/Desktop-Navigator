"""Immutable, session-scoped evidence. No inference or reconciliation."""
from dataclasses import dataclass, asdict
from enum import Enum
import math

class Source(str, Enum):
    USER = 'user'
    COMPUTER_VISION = 'computer_vision'
    OCR = 'ocr'
    VISION_MODEL = 'vision_model'
    SESSION = 'session'

class Status(str, Enum):
    CURRENT = 'current'
    HISTORICAL = 'historical'
    STALE = 'stale'
    UNKNOWN = 'unknown'

# Seconds; provisional policy, not measured validity guarantees.
TTL = {'health_fraction': 1., 'available_souls': 5., 'net_worth': 5.,
       'owned_items': 15., 'player_hero': 300., 'opponent_heroes': 30.,
       'phase': 30., 'objective': 5., 'visible_threats': 1.}

# Dialogue can span several spoken replies. Sensor freshness is unchanged.
USER_TTL = {**TTL, 'opponent_heroes': 90., 'owned_items': 120.}

def valid(field, value):
    if field == 'health_fraction':
        return type(value) in (int,float) and math.isfinite(value) and 0 <= value <= 1
    if field in ('available_souls','net_worth'):
        return type(value) is int and value >= 0
    if field in ('owned_items','opponent_heroes','visible_threats'):
        return isinstance(value,tuple) and all(isinstance(x,str) and x.strip() for x in value)
    if field == 'phase': return value in ('early_game','mid_game','late_game')
    return isinstance(value,str) and bool(value.strip())

@dataclass(frozen=True)
class ContextFact:
    field: str
    value: object
    source: Source
    observed_at: float
    session_id: str
    continuity_id: int
    evidence_id: str
    historical: bool = False

    def __post_init__(self):
        if self.field not in TTL or not valid(self.field,self.value): raise ValueError('Invalid field/value')
        if not isinstance(self.source,Source): raise ValueError('Invalid source')
        if type(self.observed_at) not in (int,float) or not math.isfinite(self.observed_at) or self.observed_at < 0: raise ValueError('Invalid monotonic timestamp')
        if not all(isinstance(x,str) and x.strip() for x in (self.session_id,self.evidence_id)): raise ValueError('Missing identity')
        if type(self.continuity_id) is not int or self.continuity_id < 0 or type(self.historical) is not bool: raise ValueError('Invalid metadata')

    def status(self, *, now, session_id, continuity_id):
        if type(now) not in (int,float) or not math.isfinite(now) or now < self.observed_at: return Status.UNKNOWN
        if session_id != self.session_id or continuity_id != self.continuity_id: return Status.UNKNOWN
        if now-self.observed_at >= (USER_TTL if self.source == Source.USER else TTL)[self.field]: return Status.STALE
        return Status.HISTORICAL if self.historical else Status.CURRENT

@dataclass(frozen=True)
class ContextSnapshot:
    session_id: str
    continuity_id: int
    now: float
    facts: tuple[ContextFact,...] = ()

    def __post_init__(self):
        if not isinstance(self.session_id,str) or not self.session_id.strip(): raise ValueError('Missing session')
        if type(self.continuity_id) is not int or self.continuity_id < 0: raise ValueError('Invalid continuity')
        if type(self.now) not in (int,float) or not math.isfinite(self.now) or self.now < 0: raise ValueError('Invalid time')
        if not isinstance(self.facts,tuple) or not all(isinstance(f,ContextFact) for f in self.facts): raise ValueError('Invalid facts')
        if len({f.evidence_id for f in self.facts}) != len(self.facts): raise ValueError('Duplicate evidence IDs')

    def inspect(self):
        result={}
        for field in TTL:
            rows=[]
            for f in self.facts:
                if f.field != field: continue
                s=f.status(now=self.now,session_id=self.session_id,continuity_id=self.continuity_id)
                rows.append({**asdict(f),'source':f.source.value,'status':s.value})
            current=[r for r in rows if r['status']=='current']
            conflict=len({r['value'] for r in current})>1
            result[field]={'status':'conflicting' if conflict else 'current' if current else 'unknown',
                           'value':current[0]['value'] if current and not conflict else None,'evidence':rows}
        return result
