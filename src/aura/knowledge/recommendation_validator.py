from aura.knowledge.reasoning_response import validate_shape
from aura.knowledge.retrieval import normalise
from aura.knowledge.constraint_validator import BUILD

def validate_recommendations(response,evidence,plan):
    validate_shape(response)
    index={e['evidence_id']:e for e in evidence}
    if len(index)!=len(evidence): raise ValueError('Duplicate evidence identifiers')
    owned={normalise(n) for n in plan.owned_items}; seen=set(); recommendations=[]
    for rec in response['recommendations']:
        if not set(plan.intents)&BUILD: raise ValueError('Purchase outside build intent')
        eid=rec['evidence_id']; e=index.get(eid)
        if not e or e['entity_type'] not in ('item','popular_item'): raise ValueError('Unknown purchase candidate')
        item=e['data'].get('item',e['data']); cost=item.get('cost'); name=e['name']
        if type(cost) is not int or cost<0: raise ValueError('Unknown item cost')
        if normalise(name) in owned or item['id'] in seen: raise ValueError('Owned or duplicate purchase')
        if plan.budget is not None and cost>plan.budget: raise ValueError('Unaffordable purchase')
        refs=rec['supporting_evidence_ids']
        if eid not in refs or any(r not in index for r in refs): raise ValueError('Invalid purchase references')
        seen.add(item['id']); recommendations.append({**rec,'item':name,'cost':cost,'affordability':'unknown' if plan.budget is None else 'within_stated_budget'})
    for advice in response['advice']:
        if any(r not in index for r in advice['evidence_ids']): raise ValueError('Invalid advice references')
    if not recommendations and not response['advice']: raise ValueError('Empty coaching response')
    return {**response,'recommendations':recommendations,'patch_verified':False,'purchase_mode':'alternatives','validation_scope':'identity, cost, ownership and reference integrity; prose not fact-checked'}
