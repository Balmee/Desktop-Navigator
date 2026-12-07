"""Read-only context reconciliation and retrieval; no advice generation."""
import re
from .context_evidence import TTL, Status

BUILD={'build','counter_build'}
TACTICAL={'emergency_survival','engagement','disengagement'}
BLOCK={'unknown','clarification','out_of_domain'}
ENTITY_FIELDS={'player_hero','opponent_heroes','owned_items','objective'}

def reconcile(snapshot,resolver):
    result={}
    for field in TTL:
        rows=[]; eligible=[]
        for f in snapshot.facts:
            if f.field!=field: continue
            status=f.status(now=snapshot.now,session_id=snapshot.session_id,continuity_id=snapshot.continuity_id)
            row={'evidence_id':f.evidence_id,'original':f.value,'source':f.source.value,'status':status.value,'observed_at':f.observed_at}
            rows.append(row)
            if status!=Status.CURRENT: continue
            grounded,diagnostics=resolver.ground_fact(f)
            row['resolution']=[r.to_dict() for r in diagnostics]
            if grounded is None:
                row['status']='unresolved'; continue
            value=grounded.value
            if isinstance(value,tuple): value=tuple(sorted(set(value)))
            row['canonical']=value; eligible.append((grounded,value))
        # Latest sample per source; ties retain conflicts.
        latest={f.source:max(g.observed_at for g,v in eligible if g.source==f.source) for f,v in eligible}
        eligible=[(f,v) for f,v in eligible if f.observed_at==latest[f.source]]
        values=[v for f,v in eligible]
        agree=bool(values) and (max(values)-min(values)<=.03 if field=='health_fraction' else all(v==values[0] for v in values))
        chosen=None
        if agree:
            chosen=max(eligible,key=lambda p:(field=='health_fraction' and p[0].source.value=='computer_vision',p[0].observed_at,p[0].evidence_id))
        result[field]={'status':'current' if chosen else 'conflicting' if values else 'unknown','value':chosen[1] if chosen else None,'selected_evidence_id':chosen[0].evidence_id if chosen else None,'evidence':rows}
    return result

class GroundedRouter:
    def __init__(self,classifier,resolver,retriever,strategy):
        self.classifier=classifier; self.resolver=resolver; self.retriever=retriever; self.strategy=strategy
    def route(self,question,snapshot):
        context=reconcile(snapshot,self.resolver)
        known={k:v['value'] for k,v in context.items() if v['status']=='current'}
        classification=dict(self.classifier.classify(question))
        intents=list(classification['intents']); primary=intents[0]
        if primary=='emergency_survival': classification['temporal']='current_reported'
        if primary in {'objective_commitment','objective_contest'} and re.search(r'\bcontest\b',question,re.I):
            primary='objective_contest'; intents=[primary]
            if re.search(r'\bor\b.*\bfarm\w*\b',question,re.I): intents.append('economy')
        missing=[]
        if primary in BUILD: missing=[k for k in ('player_hero','available_souls','owned_items') if k not in known]
        elif primary in TACTICAL: missing=[k for k in ('health_fraction','visible_threats') if k not in known]
        elif primary in {'objective_commitment','objective_contest'}: missing=['team_readiness','enemy_commitment']
        disposition='clarify' if primary in {'clarification','unknown'} else 'out_of_domain' if primary=='out_of_domain' else 'conditional' if missing else 'proceed'
        mechanical=[]; strategic=[]; warnings=[]
        if primary not in BLOCK and primary not in TACTICAL:
            # Exact mentions only, never infer player/opponent roles from mentions.
            for kind in ('hero','item','ability'):
                for entity,aliases in self.resolver.rows[kind]:
                    if re.search(r'(?<!\w)'+re.escape(entity.name)+r'(?!\w)',question,re.I):
                        resolved=self.resolver.resolve(entity.name,kind)
                        if resolved.entity is not None: mechanical.append(resolved.to_dict())
            if known.get('player_hero') and primary in BUILD:
                mechanical.extend(e.to_dict() for e in self.retriever.get_abilities(known['player_hero']).evidence)
            if primary not in {'mechanical_information'}:
                s=self.strategy.search(question,limit=5)
                strategic=s['records']; warnings.extend(s['warnings'])
        return {'classification':classification,'intents':intents,'context':context,'known':known,'missing':missing,'disposition':disposition,'mechanical':mechanical,'strategic':strategic,'warnings':warnings,'patch_verified':False}
