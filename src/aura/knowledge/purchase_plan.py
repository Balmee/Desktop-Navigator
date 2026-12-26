"""Local purchase planning. Inventory and balance are observations, never mutated here."""
import json
import re
from functools import lru_cache

from .matchup import matchup_candidates
from .mechanics_ranker import goals


def phase_for(seconds):
    # Coaching heuristics, not game rules.
    return 'early_game' if seconds < 600 else 'mid_game' if seconds < 1200 else 'late_game'


@lru_cache(maxsize=4)
def catalogue(retriever):
    with retriever._connect() as db:
        rows = db.execute('SELECT id,name,class_name,cost,raw_json FROM items WHERE shop_eligible=1').fetchall()
    names = {r['class_name']:r['name'] for r in rows}
    result = {}
    for r in rows:
        if not r['cost'] or not float(r['cost']).is_integer():
            continue
        parts = json.loads(r['raw_json']).get('component_items') or []
        result[r['name']] = (int(r['cost']), tuple(names[k] for k in parts if k in names), r['id'])
    return result


def components(shop,name,seen=()):
    if name in seen or name not in shop:
        return set()
    result = set(shop[name][1])
    for part in tuple(result):
        result.update(components(shop,part,seen+(name,)))
    return result


def quote(shop,name,owned):
    # Credit only the highest owned step per branch. Do not credit shared ancestors twice.
    parts = components(shop,name) & owned & shop.keys()
    for part in tuple(parts):
        parts -= components(shop,part)
    price = shop[name][0]
    credit = sum(shop[x][0] for x in parts)
    if credit >= price:
        return price, []
    return price-credit, sorted(parts)


def plan_purchase(coach,question,route,choices):
    known = route['known']
    budget = known.get('available_souls')
    text = question.split(';')[0]
    timing = bool(re.search(r'\bsave\b|\bupgrade\b|\bcan i afford\b|\bbuy now\b',text,re.I))
    retriever = coach.router.retriever
    shop = catalogue(retriever)
    owned = set(known.get('owned_items',()))
    blocked = owned | set(known.get('previous_items',()))
    for name in tuple(blocked):
        blocked.update(components(shop,name))
    after = None
    if '; previous recommendation: ' in question:
        after = question.split('; previous recommendation: ')[1].split(';')[0].split(', ')[0]
        blocked.add(after)
    phase = known.get('phase')
    hero = known.get('player_hero')
    popular = []
    if hero and phase and (budget is not None or after):
        popular = [e.name for e in retriever.get_popular_items(hero,phase,limit=15).evidence]
    options = [e.name for e in choices] if choices else []
    if not options:
        options = [name for name in shop if re.search(
            r'\b(?:buy|purchase|afford|upgrade to|save (?:up )?for) (?:an? )?'+re.escape(name)+r'\b',text,re.I)]
        if not options and re.search(r'\bcan i afford\b',text,re.I):
            return dict(success=True,mode='clarification',route=route,recommendations=[],
                        text='Which shop item should I check?')
        if not options and re.search(r'\bsave (?:up )?for [a-z]',text,re.I) and not re.search(r'\b(?:what|which)\b',text,re.I):
            return dict(success=True,mode='clarification',route=route,recommendations=[],
                        text='Which shop item do you want to save for?')
    if (not options and not after and hero=='The Doorman' and
            re.search(r'\bcall bell\b',text,re.I) and re.search(r'\b(?:maximize|maximise|often|more|cooldown)\b',text,re.I)):
        options = [n for n in ('Compress Cooldown','Superior Cooldown','Transcendent Cooldown')
                   if n in shop and n not in blocked and 'CooldownReduction' in coach._item_data(n).get('properties',{})][:1]
    if after and after in shop and after not in owned and not options:
        next_item = next((n for n in popular if n in shop and n not in blocked and n not in components(shop,after)),None)
        answer = f'After {after}, check your remaining souls.'
        if next_item:
            answer = f'After {after}, consider {next_item} if it fits your remaining budget.'
        return dict(success=True,mode='conditional_next',route=route,recommendations=[],text=answer)
    if options and not choices and len(options)==1:
        named = options[0]
        if named in blocked:
            if named in owned:
                answer = f'You already have {named}.'
            elif any(named in components(shop,n) for n in owned):
                answer = f'You already have an upgrade of {named}.'
            else:
                answer = f'I saw {named} earlier. Do you still have it?'
            return dict(success=True,mode='selection_unavailable',route=route,recommendations=[],text=answer)
        recent = set(known.get('previous_items',()))
        if (components(shop,named) & recent) - owned:
            possible,parts = quote(shop,named,owned | recent)
            missing = set(parts)-owned
            if missing:
                condition = ' and '.join(sorted(missing))
                return dict(success=True,mode='component_check',component=condition,route=route,recommendations=[],
                            text=f'{named} would cost about {possible} souls if you still have {condition}. Can you confirm the component?')
        if budget is None:
            cost,parts = quote(shop,named,owned)
            price = f'about {cost} souls with ' + ' and '.join(parts) if parts else f'{cost} souls'
            effect = (coach._item_data(named).get('description') or {}).get('desc','')
            fact = effect.split('. ')[0].replace(' .','.').rstrip('.')
            reason = ' '+fact+'.' if 0 < len(fact.split()) <= 16 else ''
            return dict(success=True,mode='item_quote',route=route,recommendations=[],
                        text=f'{named} costs {price}.{reason} How many souls can you spend?')
    if budget is None:
        if timing and not choices:
            return dict(success=True,mode='clarification',route=route,recommendations=[],
                        text='How many spendable souls do you have now?')
        return None
    observed = known.get('visible_equipment',{}).get('enemy')
    counter = route['intents'][0]=='counter_build' or observed or re.search(r'\bagainst\b',text,re.I)
    hits, priorities = {}, []
    covered = set()
    if counter and not (set(goals(text))-{'enemy_healing_reduction'}):
        dict_known = dict(known,owned_items=())
        ranked, priorities = matchup_candidates(text,dict_known,retriever,
                                                coach.router.resolver,coach._item_data,planning=True)
        if 'counter_evidence' in dict_known:
            known['counter_evidence'] = dict_known['counter_evidence']
        hits = {e.name:tags for e,tags in ranked}
        covered = {tag for n in owned for tag in hits.get(n,())}
        if not options and not priorities and ranked and not observed and not any(
                quote(shop,n,owned)[0] <= budget for n in hits if n in shop and n not in blocked):
            # No affordable counter yet. Prefer resistance to damage described in the kit.
            priorities = [tag for tag in ('spirit damage','weapon damage','control','mobility','sustain')
                          if any(tag in tags for tags in hits.values())]
        if not options and not priorities and (not timing or not popular):
            return None
    elif goals(text) and not options:
        return None
    if not options and not priorities and not popular:
        if timing and not counter:
            prompt = 'Which hero are you playing?' if not hero else 'Is it early, mid or late game?'
            return dict(success=True,mode='clarification',route=route,recommendations=[],text=prompt)
        return None
    if choices and not timing and not priorities and not any(components(shop,n)&owned for n in options):
        return None
    pool = options or list(hits) + popular
    eligible = {n:quote(shop,n,owned) for n in pool if n in shop and n not in blocked}
    if not eligible:
        if options:
            return dict(success=True,mode='selection_unavailable',route=route,recommendations=[],
                        text='I cannot verify another unowned choice from those items.')
        return None
    # An explicitly requested or observed gap beats an unrelated cheap purchase.
    threat = next((t for t in priorities if t not in covered and
                   any(t in hits.get(n,()) for n in eligible)),None)
    if threat:
        pool = [n for n in eligible if threat in hits.get(n,())]
    elif options:
        pool = list(eligible)
    elif priorities and covered and route['intents'][0]=='counter_build':
        return dict(success=True,mode='counter_covered',route=route,recommendations=[],
                    text='You already have an item addressing that threat. Hold your souls unless another problem comes up.')
    elif popular:
        pool = [n for n in popular if n in eligible]
    else:
        return None
    if not pool:
        return None
    def order(n):
        cost,parts = eligible[n]
        rank = popular.index(n) if n in popular else len(popular)
        if threat:
            # Prefer dedicated resistance over conditional active effects at equal cost.
            conditional = bool((coach._item_data(n).get('description') or {}).get('active'))
            return (cost,conditional,rank,n)
        return (not parts,rank,cost,n)
    pool.sort(key=order)
    target = pool[0]
    # Save a small gap for a preferred upgrade. Otherwise take an affordable phase item.
    margin = {'early_game':200,'mid_game':400,'late_game':800}.get(phase,0)
    if not threat and eligible[target][0]-budget > margin:
        target = next((n for n in pool if eligible[n][0]<=budget),
                      min(pool,key=lambda n:eligible[n][0]))
    goal = target
    if not options and not threat and eligible[target][0] > budget + margin:
        # Only buy a component if it is on the actual path to this phase item.
        steps = [n for n in components(shop,goal) if n in shop and n not in blocked]
        available = [n for n in steps if quote(shop,n,owned)[0] <= budget]
        if available:
            target = max(available,key=lambda n:(shop[n][0],n))
            eligible[target] = quote(shop,target,owned)
    cost,parts = eligible[target]
    short = max(0,cost-budget)
    decision = dict(action='save' if short else 'buy',name=target,cost=cost,
                    catalogue_cost=shop[target][0],components=parts,shortfall=short,
                    budget=budget,phase=phase,threat=threat,item_id=shop[target][2],goal=goal)
    why = ''
    if threat:
        source = next(((hero,name) for hero,items in known.get('counter_evidence',{}).items()
                       for name,tags in items.items() if threat in tags),None)
        why = f' It counters {threat}.'
        if source:
            why = f' {source[0]} showed {source[1]}. Counter their {threat}.'
            decision['opponent'],decision['observed_item'] = source
    elif goal != target:
        why = f' It builds into {goal}.'
    elif 'call bell' in text.lower() and 'CooldownReduction' in coach._item_data(target).get('properties',{}):
        why = ' Reduce the cooldown on Call Bell.'
    elif parts:
        why = ' This upgrades ' + ' and '.join(parts) + '.'
    elif target in popular:
        why = f" It's a common {phase.split('_')[0]} game pick for {hero}."
    if short:
        answer = f'Save {short} more souls for {target}.'
    else:
        answer = f'Buy {target} now for {cost} souls.'
    if parts:
        answer = (f'Save about {short} more souls for {target}.' if short else
                  f'Upgrade to {target} now for about {cost} souls.')
    elif not short and not known.get('owned_items'):
        answer = f'If you do not own it, buy {target} now for {cost} souls.'
    if re.search(r'\bcan i afford\b',text,re.I) and not short:
        answer = f'Yes, {target} costs ' + ('about ' if parts else '') + f'{cost} souls.'
    elif not short and len(owned)>=12 and not parts:
        answer = f'If you have space, buy {target} for {cost} souls.'
    return dict(success=True,mode='purchase_plan',route=route,plan=decision,text=answer+why,
                recommendations=[] if short else [dict(name=target,cost=cost,evidence_id='item:'+str(shop[target][2]))])

