"""Check actual replay output against historical shopping failures and invariants."""
import json
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path('tests').resolve()))
from run_fast_voice_b import create_coach
from aura.knowledge.purchase_plan import catalogue, components, quote


def audit(folder, shop, expected):
    source = json.loads((folder/'report.json').read_bytes())['turns']
    replay = json.loads((folder/'replay-44e4.json').read_bytes())
    assert len(source)==len(replay)
    counts = Counter()
    errors = []
    def check(i,key,condition):
        counts[key]+=1
        if not condition:
            errors.append([i,key])
    for i,(original,row) in enumerate(zip(source,replay),1):
        result = row['result']
        check(i,'transcript',row['turn']==i and result['raw_transcript']==original['raw_transcript'])
        check(i,'completed',result['success'])
        known = result.get('route',{}).get('known',{})
        owned = set(known.get('owned_items',()))
        prior = set(known.get('previous_items',()))
        blocked = owned | prior
        for n in tuple(blocked):
            blocked.update(components(shop,n))
        plan = result.get('plan')
        budget = known.get('available_souls')
        if plan:
            check(i,'shortfall',plan['shortfall']==max(0,plan['cost']-budget))
            check(i,'buy_or_save',plan['action']==('buy' if plan['cost']<=budget else 'save'))
            check(i,'plan_cost',plan['cost']==quote(shop,plan['name'],owned)[0])
            check(i,'plan_exclusions',plan['name'] not in blocked)
            if plan.get('observed_item'):
                theirs = known.get('visible_equipment',{}).get('enemy',{}).get(plan['opponent'],[])
                check(i,'enemy_source',plan['observed_item'] in theirs)
        for rec in result.get('recommendations',[]):
            check(i,'item_exclusions',rec['name'] not in blocked)
            check(i,'item_cost',quote(shop,rec['name'],owned)[0]==rec['cost'])
            if budget is not None:
                check(i,'affordable',rec['cost']<=budget)
        if row['inventory'].get('view')=='unknown':
            check(i,'unknown_view',all(e['source']=='tab' for e in result.get('live_context',{}).get('equipment',[])))
        if i in expected:
            check(i,'answer',expected[i].lower() in (result.get('text') or '').lower())
    if len(replay)==87:
        for i,later in [(49,57),(68,69)]:
            original = {e['item'] for e in source[i-1]['live_context']['equipment'] if e['role']=='self'}
            teammate = {e['item'] for e in source[later-1]['live_context']['equipment'] if e['hero']=='Calico'}
            check(i,'calico_fixture',original==teammate and len(original)>=7)
            check(i,'calico_quarantined',replay[i-1]['inventory']['ignored_hud']==len(original))
        check(58,'occluded_tankbuster','Tankbuster' in replay[57]['inventory']['previous_items']
              and replay[57]['result']['plan']['name']!='Tankbuster')
        check(52,'conditional_next',replay[51]['result']['mode']=='conditional_next' and
              not replay[51]['result'].get('recommendations'))
        check(70,'weapon',replay[69]['result']['plan']['threat']=='weapon damage')
        check(71,'spirit',replay[70]['result']['plan']['threat']=='spirit damage')
    report = dict(turns=len(source),checks=counts,errors=errors,
                  reconstructed=[r['turn'] for r in replay if r['reconstructed']],
                  scope='Logged transcripts and partial snapshots only. Camera labels inferred conservatively from health. No independent validation of images, audio, latency or tactical optimality.')
    (folder/'audit-44e4.json').write_text(json.dumps(report,indent=2))
    print(folder.name,report)
    return errors


if __name__=='__main__':
    shop = catalogue(create_coach().router.retriever)
    base = Path('data/validation/fast_coaching_43b')
    first = audit(base/'20261225-225334',shop,{
        44:'Allies',71:'Greater Expansion 2400',74:'Spirit Resilience',78:'Hold off',
        79:'Tankbuster',98:'3200',100:'Transcendent Cooldown 3200',101:'Transcendent Cooldown 3200'})
    second = audit(base/'20261225-233552',shop,{
        2:'Mystic Burst',15:'Mystic Expansion',16:'Mystic Expansion',17:'Extra Charge',
        37:'Feed The Birds',38:'Spirit Resilience',39:'Tankbuster',46:'Enemies',
        49:'Compress Cooldown',51:'Call Bell',62:'4800',64:'Vyper',68:'weapon damage',80:'structure damage'})
    if first or second:
        raise SystemExit(1)
