"""Mechanics-derived candidate retrieval; no hero-to-item lookup table."""
import re,json
from collections import Counter
from .grounded_knowledge import compact_evidence
from .mechanics_ranker import matches

RULES=(('sustain',r'\bheal(?:s|ing|ed|er|ers)?\b|regeneration|lifesteal',r'','enemy_healing_reduction'),
       ('spirit damage',r'spirit damage',r'\b(?:gain\w*|grant\w*)[^.]{0,60}\bspirit resist',None),
       ('weapon damage',r'weapon damage|bullet damage|fire rate',r'\b(?:gain\w*|grant\w*)[^.]{0,60}\bbullet resist|bullet damage immunity',None),
       ('mobility',r'\bfly\w*|\bflight\b|airborne|move speed|dash',r'\bstun\w*|immobiliz\w*|movement slow',None),
       ('control',r'\bstun\w*|\bslow\w*|silence',r'debuff resist|remove debuff',None))

def item_threats(data):
    """Positive offensive mechanics only. Reducing enemy healing is not sustain."""
    props = data.get('properties', {})
    def positive(key):
        try:
            return float(str(props[key]['value']).rstrip('%')) > 0
        except (KeyError, TypeError, ValueError):
            return False
    desc = (data.get('description') or {}).get('desc','').lower()
    tags = []
    if any(positive(k) for k in ('AbilityLifestealPercentHero','BulletLifestealPercent','HealAmpCastPercent','TotalHealthRegen')):
        tags.append('sustain')
    if positive('BonusFireRate') or positive('BaseAttackDamagePercent') or 'gain fire rate' in desc:
        tags.append('weapon damage')
    # A trigger condition ("when you deal spirit damage") isn't a damage source.
    effect = re.sub(r'\b(?:when|after|if|whenever) you deal .{0,25}?spirit damage\b','',desc)
    if re.search(r'deal(?:s|ing)? .{0,25}spirit damage|spirit amp',effect):
        tags.append('spirit damage')
    if re.search(r'apply a stun|build up to a silence|immobilize an enemy',desc):
        tags.append('control')
    return tags


def observed_threats(question,known,resolver,item_data):
    targets=[e.name for e,_ in resolver.rows['hero'] if re.search(r'(?<!\w)'+re.escape(e.name)+r'(?!\w)',question,re.I) and e.name!=known.get('player_hero')]
    enemies = known.get('visible_equipment',{}).get('enemy',{})
    if re.search(r'counter (?:the )?enemy team',question,re.I):
        targets = list(enemies)
    targets=targets or list(known.get('opponent_heroes',()))
    if not targets:
        targets = list(enemies)
    # Match threats from observed opponents only. Friendly equipment is not a threat.
    evidence = {}
    counts = Counter()
    if item_data:
        for hero in dict.fromkeys(targets):
            for name in enemies.get(hero,[]):
                tags = item_threats(item_data(name))
                if tags:
                    evidence.setdefault(hero,{})[name] = tags
                    counts.update(tags)
    if evidence:
        known['counter_evidence'] = evidence
    return targets, counts


def matchup_candidates(question,known,retriever,resolver,item_data=None,*,planning=False):
    targets,counts = observed_threats(question,known,resolver,item_data)
    abilities=[]
    for hero in dict.fromkeys(targets):
        for e in retriever.get_abilities(hero).evidence:
            d=compact_evidence(e)['data']['ability']; abilities.append({'owner':hero,'name':e.name,'description':d.get('description',{})})
    text=json.dumps(abilities).casefold(); q=question.casefold()
    explicit=[r for r in RULES if re.search(r[1],q)]
    observed = sorted((r for r in RULES if counts[r[0]]),key=lambda r:-counts[r[0]])
    secondary = [r for r in RULES if r not in observed and re.search(r[1],text)]
    wanted=explicit or observed + secondary
    airborne = bool(re.search(r'\b(?:fly\w*|flight|airborne)\b', q))
    direct = []
    ranked=[]; owned={x.casefold() for x in known.get('owned_items',())}
    if wanted:
        from .purchase_plan import catalogue, quote
        shop = catalogue(retriever)
        with retriever._connect() as c:
            rows=c.execute('SELECT id,name,class_name,cost,raw_json FROM items WHERE shop_eligible=1').fetchall()
        for row in rows:
            if not planning and known.get('available_souls') is not None and (row['name'] not in shop or quote(shop,row['name'],set(known.get('owned_items',())))[0]>known['available_souls']): continue
            e=retriever._evidence(row,'item',1.0,'matchup_mechanics')
            if e.name.casefold() in owned: continue
            d=compact_evidence(e)['data']; desc=json.dumps(d.get('description',{})).casefold()
            hit=[r[0] for r in wanted if (matches(d,r[3]) if r[3] else re.search(r[2],desc))]
            if 'weapon damage' not in hit and any(r[0]=='weapon damage' for r in wanted) and 'immune to bullets' in desc:
                hit.append('weapon damage')
            if hit:
                ranked.append((e,hit))
                if airborne and 'mobility' in hit and 'airborne' in desc and re.search(r'\bstun\w*',desc):
                    direct.append((e,hit))
    if direct:
        ranked = direct
    ranked.sort(key=lambda x:(x[0].data.get('cost') or 0,-len(x[1]),x[0].name))
    if planning:
        return ranked, [rule[0] for rule in wanted if rule in explicit or rule in observed]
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
