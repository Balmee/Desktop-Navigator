"""Conservative rendering. Never treat unrestricted prose as validated facts."""
import re
from aura.knowledge.retrieval import normalise

def role_context(plan,evidence):
    heroes={e['data']['id']:e['name'] for e in evidence if e['entity_type']=='hero'}
    roles={'player':plan.player_hero,'opponents':list(plan.opponent_heroes),'abilities':[]}
    for e in evidence:
        if e['entity_type']=='ability':
            owner=heroes.get(e['data'].get('hero_id'))
            role='unknown' if not owner else 'player' if plan.player_hero and normalise(owner)==normalise(plan.player_hero) else 'opponent' if normalise(owner) in {normalise(n) for n in plan.opponent_heroes} else 'other'
            roles['abilities'].append({'name':e['name'],'owner':owner,'role':role})
    return roles

def render_response(response,plan,evidence,mode):
    if mode=='build':
        # Only authoritative fields are rendered. Free-form purchase reasons are not certified.
        recs=response['recommendations']
        if not recs: raise ValueError('No validated purchase candidates')
        parts=[f"{r['item']} ({r['cost']} souls)" for r in recs]
        return 'Consider '+ ' or '.join(parts)+'. '+('These are alternatives within your stated budget.' if plan.budget is not None else 'Your available spending budget is unknown.')+' Based on the local, patch-unverified catalogue.'
    roles=role_context(plan,evidence)
    texts=[a['text'] for a in response['advice']]
    if not texts: raise ValueError('No advice')
    text=' '.join(texts)
    if re.search(r'\bE\d+\b',text): raise ValueError('Internal reference in advice')
    if mode!='information' and re.search(r'\b(buy|purchase|shop for|build into)\b',text,re.I): raise ValueError('Unvalidated purchase prose')
    if mode=='matchup':
        # Conservative rejection of any named non-player ability, including legitimate warnings.
        for a in roles['abilities']:
            if a['role']!='player' and re.search(r'(?<!\w)'+re.escape(a['name'])+r'(?!\w)',text,re.I): raise ValueError('Non-player ability in matchup advice')
    return text
