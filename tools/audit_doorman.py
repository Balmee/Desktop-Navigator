"""Check replay invariants without interpreting successful generation as correctness."""
from collections import Counter
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path('tests').resolve()))
from run_fast_voice_b import create_coach
from aura.knowledge.purchase_plan import catalogue, components, phase_for, quote


def main():
    root = Path('data/validation/fast_coaching_43b/20261225-225334')
    source = json.loads((root/'report.json').read_bytes())
    rows = json.loads((root/'replay-44d.json').read_bytes())
    assert len(rows)==len(source['turns'])==110
    shop = catalogue(create_coach().router.retriever)
    errors = []
    checks = Counter()
    def check(number,key,ok):
        checks[key] += 1
        if not ok:
            errors.append([number,key])
    for i,(row,original) in enumerate(zip(rows,source['turns']),1):
        result = row['result']
        check(i,'transcript',row['turn']==i and result['raw_transcript']==original['raw_transcript'])
        check(i,'completed',result['success'])
        route = result.get('route',{})
        known = route.get('known',{})
        balance = known.get('available_souls')
        owned = set(known.get('owned_items',()))
        blocked = owned.copy()
        for n in owned:
            blocked.update(components(shop,n))
        plan = result.get('plan')
        if plan:
            check(i,'shortfall',plan['shortfall']==max(0,plan['cost']-balance))
            check(i,'action',plan['action']==('buy' if plan['cost']<=balance else 'save'))
            check(i,'plan_cost',plan['cost']==quote(shop,plan['name'],owned)[0])
            check(i,'plan_ownership',plan['name'] not in blocked)
        for item in result.get('recommendations',[]):
            name = item['name']
            check(i,'ownership',name not in blocked)
            check(i,'price',item['cost']==quote(shop,name,owned)[0])
            if balance is not None:
                check(i,'affordable',balance>=item['cost'])
            if route.get('spoken_options'):
                check(i,'selection',name in route['spoken_options'])
    for i,phrase in {6:'90 more',27:'Hotel Guest',29:'shop options',44:'Allies',63:'Bullet Resilience',
                     71:'Greater Expansion 2400',72:'Superior Cooldown 3200',74:'Spirit Resilience',
                     78:'Hold off',79:'Greater Expansion',84:'Hotel Guest',98:'3200',
                     100:'Transcendent Cooldown 3200',101:'Transcendent Cooldown 3200',
                     102:'3,200'}.items():
        check(i,'specific_response',phrase in (rows[i-1]['result'].get('text') or ''))
    check(109,'silence',rows[108]['result'].get('mode')=='silent')
    last = None
    coverage = Counter()
    for o in source['live']['observations']:
        if not o['frame_available']:
            last = None
            continue
        coverage['frames'] += 1
        balance = o.get('available_souls') is not None
        coverage['balance'] += balance
        if o.get('match_seconds') is not None:
            last = o
            coverage['clock'] += 1
            coverage['both'] += balance
        elif last:
            elapsed = o['monotonic_timestamp']-last['monotonic_timestamp']
            s = last['match_seconds']
            if 0<=elapsed<=30 and phase_for(s)==phase_for(s+elapsed+1):
                coverage['additional_phase'] += 1
                coverage['additional_phase_with_balance'] += balance
    report = dict(turns=len(rows),reconstructed=[r['turn'] for r in rows if r['reconstructed']],
                  modes=Counter(r['result'].get('mode') for r in rows),checks=checks,errors=errors,
                  coverage=coverage,scope='Transcript and saved observations only. No independent HUD labels, audio, live timing or expert strategy scores.')
    print(report)
    (root/'audit-44d.json').write_text(json.dumps(report,indent=2))
    if errors:
        raise SystemExit(1)


if __name__=='__main__':
    main()
