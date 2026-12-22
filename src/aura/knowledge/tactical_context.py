"""Bounded situation features, not a second inference model."""
import re, math

def health_band(fraction, other=None):
    """Approximate visual HP. Preserve uncertainty around the 20% decision."""
    if fraction is None or not math.isfinite(fraction) or not 0 <= fraction <= 1:
        return 'unknown'
    values = (fraction,) if other is None else (fraction, other)
    if max(values) < .17:
        return 'low'
    if min(values) > .23:
        return 'normal'
    return 'borderline'

def situation(question, live):
    q=question.casefold(); live=live or {}; h=live.get('health_fraction'); age=live.get('health_age_seconds')
    fresh=live.get('available') and isinstance(age,(int,float)) and 0<=age<1 and isinstance(h,(int,float)) and math.isfinite(h) and 0<=h<=1
    trends=[t for t in live.get('health_trends',[]) if fresh and t.get('available') and t.get('window_seconds')==3 and t.get('observed_duration_seconds',0)>=2.4]
    rapid=any(t.get('change_pp',0)<=-20 for t in trends)
    band = health_band(h if fresh else None)
    danger=bool(rapid or band=='low' or re.search(r'nearly dead|about to die|two enemies.*chas|lead dead',q))
    unsupported=bool(re.search(r'no (?:minions|troopers)|without (?:minions|troopers)',q))
    return {'estimated_health':h if fresh else None,'health_band':band,'three_second_trends':trends,'survival_priority':danger,'reported_no_troopers':unsupported,'objective':next((x for x in ('walker','guardian') if re.search(r'\b'+x+r'\b',q)),None)}

def validate_situation(advice,s):
    if s['survival_priority'] and re.search(r"\b(?:don['\u2019]t|do not|never|avoid)\s+(?:move away|retreat|disengage|escape|back off|fall back)\b",advice,re.I):
        raise ValueError('Survival priority contradicted')
    if s['survival_priority'] and not re.search(r'\b(?:retreat(?:ing)?|disengag(?:e|ing|ement)|escap(?:e|ing)|move backward|move away from (?:the )?(?:enemy|enemies|danger|fight)|cover|break line of sight|fall back|back off)\b',advice,re.I):
        raise ValueError('Survival priority not addressed')
    if s['reported_no_troopers'] and s['objective']=='walker' and not re.search(r'\b(?:wait|retreat|disengage|back off|fall back|troopers|wave)\b',advice,re.I):
        raise ValueError('Reported lack of troopers not addressed')


def validate_observation_claims(advice, question, state):
    """Reject unsupported present-tense claims, even on the strategic path."""
    if (re.search(r"\byou(?:['\u2019]re| are) (?:alone|isolated|surrounded|on your own)\b", advice, re.I)
            and not re.search(r"\b(?:alone|isolated|surrounded|on my own)\b", question, re.I)):
        raise ValueError('Unverified surroundings')
    health = state['estimated_health']
    if re.search(r'\b(?:at|with|have|has) full health\b', advice, re.I) and health != 1:
        raise ValueError('Unverified full health')
    if re.search(r'\b(?:health (?:is )?(?:dropping|falling|decreasing)|losing health)\b', advice, re.I):
        threshold = -20 if re.search(r'\b(?:fast|rapidly|quickly)\b', advice, re.I) else -1
        if not any(t.get('change_pp', 0) <= threshold for t in state['three_second_trends']):
            raise ValueError('Unverified health trend')
