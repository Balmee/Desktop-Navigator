"""Mechanics-derived candidate retrieval; no hero-to-item lookup table."""
import re,json
from .grounded_knowledge import compact_evidence
from .mechanics_ranker import matches

RULES=(('sustain',r'\bheal\w*|regeneration|lifesteal',r'','enemy_healing_reduction'),
       ('spirit damage',r'spirit damage',r'\b(?:gain\w*|grant\w*)[^.]{0,60}\bspirit resist',None),
       ('weapon damage',r'weapon damage|bullet damage|fire rate',r'\b(?:gain\w*|grant\w*)[^.]{0,60}\bbullet resist|bullet damage immunity',None),
       ('mobility',r'\bfly\w*|\bflight\b|airborne|move speed|dash',r'\bstun\w*|immobiliz\w*|movement slow',None),
       ('control',r'\bstun\w*|\bslow\w*|silence',r'debuff resist|remove debuff',None))

def matchup_candidates(question,known,retriever,resolver):
    targets=[e.name for e,_ in resolver.rows['hero'] if re.search(r'(?<!\w)'+re.escape(e.name)+r'(?!\w)',question,re.I) and e.name!=known.get('player_hero')]
    enemies = known.get('visible_equipment',{}).get('enemy',{})
    targets=targets or list(known.get('opponent_heroes',()))
    if not targets:
        targets = list(enemies)
    abilities=[]
    for hero in dict.fromkeys(targets):
        for e in retriever.get_abilities(hero).evidence:
            d=compact_evidence(e)['data']['ability']; abilities.append({'owner':hero,'name':e.name,'description':d.get('description',{})})
    # Match threats from observed opponents only. Friendly equipment is not a threat.
    effects = known.get('equipment_effects', {})
    threats = [effects[name] for hero in targets for name in enemies.get(hero,[]) if name in effects]
    text=json.dumps(abilities + threats).casefold(); q=question.casefold()
    explicit=[r for r in RULES if re.search(r[1],q)]
    wanted=explicit or [r for r in RULES if re.search(r[1],text)]
    airborne = bool(re.search(r'\b(?:fly\w*|flight|airborne)\b', q))
    direct = []
    ranked=[]; owned={x.casefold() for x in known.get('owned_items',())}
    if wanted:
        with retriever._connect() as c:
            rows=c.execute('SELECT id,name,class_name,cost,raw_json FROM items WHERE shop_eligible=1').fetchall()
        for row in rows:
            if known.get('available_souls') is not None and (row['cost'] is None or row['cost']>known['available_souls']): continue
            e=retriever._evidence(row,'item',1.0,'matchup_mechanics')
            if e.name.casefold() in owned: continue
            d=compact_evidence(e)['data']; desc=json.dumps(d.get('description',{})).casefold()
            hit=[r[0] for r in wanted if (matches(d,r[3]) if r[3] else re.search(r[2],desc))]
            if hit:
                ranked.append((e,hit))
                if airborne and 'mobility' in hit and 'airborne' in desc and re.search(r'\bstun\w*',desc):
                    direct.append((e,hit))
    if direct:
        ranked = direct
    ranked.sort(key=lambda x:(x[0].data.get('cost') or 0,-len(x[1]),x[0].name))
    # Round-robin mechanics coverage, not popularity.
    chosen=[]; ids=set()
    for goal,*_ in wanted:
        for e,hit in ranked:
            if goal in hit and e.entity_id not in ids:
                chosen.append((e,hit)); ids.add(e.entity_id); break
    for e,hit in ranked:
        if len(chosen)>=4: break
        if e.entity_id not in ids: chosen.append((e,hit)); ids.add(e.entity_id)
    return chosen[:4],abilities
