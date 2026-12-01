"""Bound complete JSON evidence records without truncating mechanics mid-record."""
import json
from aura.knowledge.grounded_knowledge import compact_evidence
from aura.knowledge.retrieval import normalise
from aura.knowledge.mechanics_ranker import goals,matches

def encode(records):
    return json.dumps(records,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')

def assemble_evidence(evidence,plan,maximum_bytes=16384):
    if type(maximum_bytes) is not int or maximum_bytes<2: raise ValueError('Invalid evidence budget')
    owned={normalise(n) for n in plan.owned_items}
    explicit={normalise(n) for n in (*plan.referenced_items,*plan.referenced_abilities)}
    wanted=goals(' '.join(plan.desired_effects))
    ranked=[]; excluded=0
    for e in evidence:
        d=compact_evidence(e); record=d['data'].get('item',d['data'].get('ability',d['data']))
        item=e.entity_type in ('item','popular_item'); named=normalise(e.name) in explicit
        if item and not named and (normalise(e.name) in owned or (plan.budget is not None and (type(record.get('cost')) not in (int,float) or record['cost']>plan.budget))):
            excluded+=1; continue
        priority=0 if named or e.entity_type=='hero' else 1 if item and any(matches(record,g) for g in wanted) else 2 if e.entity_type=='ability' else 3 if e.entity_type=='popular_item' else 4
        key=('item' if item else e.entity_type,e.entity_id)
        ranked.append((priority,-e.relevance,e.evidence_id,key,d))
    ranked.sort(key=lambda x:x[:3]); seen=set(); selected=[]; omitted=[]
    for _,_,eid,key,d in ranked:
        if key in seen: omitted.append(eid); continue
        if len(encode(selected+[d]))>maximum_bytes: omitted.append(eid); continue
        selected.append(d); seen.add(key)
    return {'evidence':selected,'evidence_bytes':len(encode(selected)),'maximum_bytes':maximum_bytes,'omitted_evidence_ids':omitted,'excluded_count':excluded,'patch_verified':False}
