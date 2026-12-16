"""Constrain spoken choices to shop entries and separate visible equipment by role."""
import re


def selection(question, resolver):
    """None means ordinary routing. Empty means ambiguous selection."""
    text = question.split(';')[0].strip()
    cue = re.search(r'\b(?:choose between|choose from|choose|pick from|pick|buy|go for|deciding between|options are|choices are|choice of|between)\b', text, re.I)
    if cue and not re.search(r'\b(?:or|versus|vs)\b',text[:cue.start()],re.I):
        text = text[cue.end():].strip(' :,-')
        text = re.sub(r'^(?:against|for)\s+[^,:]+[,:]\s*','',text,flags=re.I)
    text = re.sub(r'^(?:I (?:have|can get)|my options are) +(?=[^,]*\bor\b)','',text,flags=re.I)
    text = re.split(r',?\s+(?:what|which) (?:one |item )?should\b',text,flags=re.I)[0]
    if not re.search(r'\b(?:or|versus|vs|and)\b|,', text, re.I):
        return None
    text = re.split(r'\s+(?:against|for|with|to counter|if I|when)\b|[?!]', text, maxsplit=1, flags=re.I)[0]
    options = [v.strip(' .') for v in re.split(r',\s*(?:or |and )?|\s+(?:or|versus|vs\.?|and)\s+',text,flags=re.I) if v.strip(' .')]
    catalogue = {e.name.casefold(): e for e,_ in resolver.rows['item']}
    found = [catalogue[v.casefold()] for v in options if v.casefold() in catalogue]
    if not found or len(options)<2:
        return None
    if len(found)!=len(options) or len(found)>4:
        return [] if cue or re.search(r'\bor\b',text,re.I) else None
    return list({e.name:e for e in found}.values())


def equipment(live, resolver, player):
    result = {}
    items = {e.name for e,_ in resolver.rows['item']}
    heroes = {e.name for e,_ in resolver.rows['hero']}
    for row in (live or {}).get('equipment', []):
        if not (live.get('available') and row.get('score',0)>=.86 and
                0 <= row.get('age_seconds',-1) < (30 if row.get('source')=='tab' else 4)):
            continue
        role, hero = row['role'], row['hero']
        if role not in ('self','ally','enemy') or hero not in heroes:
            continue
        if (role == 'self') != (hero == player) or row['item'] not in items:
            continue
        result.setdefault(role,{}).setdefault(hero, set()).add(row['item'])
    return {role:{hero:sorted(names) for hero,names in group.items()} for role,group in result.items()}
