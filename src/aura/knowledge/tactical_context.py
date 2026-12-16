"""Bounded situation features, not a second inference model."""
import re, math

def situation(question, live):
    q=question.casefold(); live=live or {}; h=live.get('health_fraction'); age=live.get('health_age_seconds')
    fresh=live.get('available') and isinstance(age,(int,float)) and 0<=age<1 and isinstance(h,(int,float)) and math.isfinite(h) and 0<=h<=1
    trends=[t for t in live.get('health_trends',[]) if fresh and t.get('available') and t.get('window_seconds')==3 and t.get('observed_duration_seconds',0)>=2.4]
    rapid=any(t.get('change_pp',0)<=-20 for t in trends)
    danger=bool(rapid or (fresh and h<=.2) or re.search(r'nearly dead|about to die|two enemies.*chas|lead dead',q))
    unsupported=bool(re.search(r'no (?:minions|troopers)|without (?:minions|troopers)',q))
    return {'estimated_health':h if fresh else None,'three_second_trends':trends,'survival_priority':danger,'reported_no_troopers':unsupported,'objective':next((x for x in ('walker','guardian') if re.search(r'\b'+x+r'\b',q)),None)}

def validate_situation(advice,s):
    if s['survival_priority'] and re.search(r"\b(?:don['\u2019]t|do not|never|avoid)\s+(?:move away|retreat|disengage|escape|back off|fall back)\b",advice,re.I):
        raise ValueError('Survival priority contradicted')
    if s['survival_priority'] and not re.search(r'\b(?:retreat(?:ing)?|disengag(?:e|ing|ement)|escap(?:e|ing)|move backward|move away from (?:the )?(?:enemy|enemies|danger|fight)|cover|break line of sight|fall back|back off)\b',advice,re.I):
        raise ValueError('Survival priority not addressed')
    if s['reported_no_troopers'] and s['objective']=='walker' and not re.search(r'\b(?:wait|retreat|disengage|back off|fall back|troopers|wave)\b',advice,re.I):
        raise ValueError('Reported lack of troopers not addressed')
