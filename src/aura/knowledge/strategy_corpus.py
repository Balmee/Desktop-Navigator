"""Local curated strategy records; no network or database mutation."""
import json
from pathlib import Path

MECHANICS = 'https://deadlock.wiki/Mechanics'
STRATEGY = 'https://deadlock.wiki/Strategy'
MAP = 'https://deadbuff.net/wiki'
# Original summaries and explicitly labelled engineering inferences.
SEED = [
('economy.souls','economy','mechanic','Souls fund item purchases; lane troopers and neutral camps provide income.',MECHANICS),
('economy.routing','economy','principle','Compare safe lane income with nearby camp income and travel time. Avoid abandoning accessible waves without a reason.',STRATEGY),
('laning.recovery','laning','principle','When behind, weigh safe income and structure defense against the risk of dying to stronger opponents. Request support or rotate when remaining is unsafe.',STRATEGY),
('rotation.pressure','rotation','principle','Consider lane pressure, ally positions and missed farm before rotating. A rotation should have a concrete purpose.',STRATEGY),
('combat.cover','combat','principle','Use available cover to reduce exposure; check enemy positions and escape options before committing.',STRATEGY),
('combat.outnumbered','combat','principle','Numerical disadvantage increases risk. Consider disengagement unless health, resources, terrain or enemy vulnerability justify fighting.',STRATEGY),
('teamfight.commit','teamfight','principle','Evaluate ally readiness and enemy threats before committing; do not assume allies can follow.',STRATEGY),
('objectives.midboss','objectives','mechanic','Mid-Boss is a neutral objective associated with the team Rejuvenator reward.',MECHANICS),
('objectives.contest','objectives','principle','Before starting a contested objective, consider enemy availability, allied support, damage capacity and retreat options.',STRATEGY),
('endgame.patron','endgame','mechanic','Destroying the enemy Patron is the victory condition; shrine defenses must be removed to expose it.',MAP),
('endgame.commit','endgame','principle','Before committing to the final objective, establish its vulnerability and whether defenders can stop the push.',MAP),
('builds.counter','builds','principle','Select items by verified effects that address the actual problem, rather than matching a damage-type keyword. Check budget and ownership.',MECHANICS),
('counterplay.ability','counterplay','principle','Identify the actual enemy ability and its restrictions before recommending a counter. If identification is uncertain, ask or give conditional advice.',MECHANICS),
('terminology.farm','terminology','mechanic','Farming means acquiring souls and buffs through gameplay activities, including lane and neutral resources.',MECHANICS),
]

def records():
    return [dict(id=i,category=c,kind=k,text=t,source_url=u,reviewed_on='2026-12-01',patch_verified=False,provenance='source_summary' if k=='mechanic' else 'engineering_inference') for i,c,k,t,u in SEED]

def validate(rows):
    ids=set()
    for r in rows:
        if r['id'] in ids or not r['text'].strip() or not r['source_url'].startswith('https://') or r['patch_verified'] is not False or r['kind'] not in ('mechanic','principle'):
            raise ValueError(f'Invalid record: {r}')
        ids.add(r['id'])
    return len(ids)

def export(path):
    rows=records(); validate(rows)
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'schema_version':1,'records':rows},indent=2),encoding='utf-8')
    return path
