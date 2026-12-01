"""Conservative property-based retrieval across the complete shop catalogue."""
import json
import re
import time
from dataclasses import dataclass
from aura.knowledge.retrieval import RetrievalResult
from aura.knowledge.grounded_knowledge import compact_record

# Property identifiers, not item names. Conditional effects remain conditional.
RULES = {
    'enemy_healing_reduction': ('HealAmpReceivePenaltyPercent',),
    'personal_healing': ('HealAmpCastPercent','OutOfCombatHealthRegen','TotalHealthRegen','AbilityLifestealPercentHero','BulletLifestealPercent','HealOnKill','HealthRegen'),
    'magazine_capacity': ('BonusClipSizePercent',),
    'movement_speed': ('BonusMoveSpeed','ActiveBonusMoveSpeed'),
}
PATTERNS = {
    'enemy_healing_reduction': r'anti[- ]?heal|healing (?:suppression|reduction)|reduc\w* (?:the )?(?:enemy|opponent)[\w ]*healing',
    'personal_healing': r'(?:personal|self)[ -]heal|lifesteal|regeneration|increase (?:your |personal )?healing',
    'magazine_capacity': r'magazine capacity|max ammo|clip size|ammo capacity',
    'movement_speed': r'increase (?:your |personal )?(?:move|movement) speed|(?:move|movement) speed bonus',
}

def goals(text):
    return tuple(k for k,p in PATTERNS.items() if re.search(p,text,re.I))

def matches(record, goal):
    props=record.get('properties',{})
    if goal=='enemy_healing_reduction':
        desc=json.dumps(record.get('description',{})).casefold()
        # Do not infer enemy targeting from a property name alone.
        if not re.search(r'enem|target|opponent',desc) or re.search(r'reduces the effect of enemy applied healing reduction',desc): return ()
    out=[]
    for key in RULES.get(goal,()):
        prop=props.get(key,{})
        try:
            raw=str(prop.get('value','')).strip()
            pattern=r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:m(?:/s)?)?' if goal=='movement_speed' else r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)%?'
            if not re.fullmatch(pattern,raw): continue
            value=float(re.sub(r'(?:m(?:/s)?|%)$','',raw))
        except (ValueError,TypeError): continue
        if value>0 or (goal=='enemy_healing_reduction' and value<0): out.append(key)
    return tuple(out)

class MechanicsRanker:
    def __init__(self,retriever,semantic_search=None):
        self.retriever=retriever; self.semantic_search=semantic_search
    def search(self,query,maximum_cost=None,limit=10):
        start=time.perf_counter(); wanted=goals(query)
        if not wanted:
            search=self.semantic_search.search if self.semantic_search else self.retriever.search_items
            return search(query=query,maximum_cost=maximum_cost,limit=limit)
        with self.retriever._connect() as c:
            rows=c.execute('SELECT id,name,class_name,cost,raw_json FROM items WHERE shop_eligible=1 ORDER BY id').fetchall()
        ranked=[]
        for row in rows:
            if maximum_cost is not None and (row['cost'] is None or row['cost']>maximum_cost): continue
            record=compact_record(json.loads(row['raw_json']))
            hit=tuple(g for g in wanted if matches(record,g))
            if hit: ranked.append((len(hit)/len(wanted),row))
        ranked.sort(key=lambda x:(-x[0],x[1]['cost'] if x[1]['cost'] is not None else float('inf'),x[1]['id']))
        evidence=tuple(self.retriever._evidence(row,'item',score,'mechanics_match') for score,row in ranked[:limit])
        return RetrievalResult(query,evidence,(time.perf_counter()-start)*1000,('Recognised property matches only; activation and patch compatibility require review.',))
