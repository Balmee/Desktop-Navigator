"""Conservative validation of model-generated query plans."""
from dataclasses import dataclass, replace
import re
from aura.knowledge.query_plan import QueryIntent, QueryPlan, validate_query_plan

BUILD = {QueryIntent.BUILD_RECOMMENDATION, QueryIntent.COUNTER_BUILD, QueryIntent.BUDGET_RECOMMENDATION}
INFO = {QueryIntent.HERO_INFORMATION, QueryIntent.ABILITY_INFORMATION, QueryIntent.ITEM_INFORMATION}
NUMBER = r'(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?![\w.,])'


def validated_budget(question, context=None):
    """Accept explicit spending phrases only; context must be trusted by caller."""
    q = question.casefold()
    if re.search(r"(?:don't know|do not know|unknown|not sure|unsure|no idea)[^.!?]{0,50}(?:available|spend|budget)", q):
        return None
    patterns = [rf'({NUMBER})\s+(?:available\s+souls|souls\s+(?:to spend|available|unspent))',
                rf'(?:available souls|spending budget|budget)\s*(?:is|of|:|=)?\s*({NUMBER})',
                rf'(?:only\s+got|only\s+have)\s+({NUMBER})\s+souls']
    values = set()
    for pattern in patterns:
        for m in re.finditer(pattern, q):
            # Reject negated, hypothetical or qualified statements conservatively.
            prefix = q[max(0,m.start()-45):m.start()]
            if re.search(r"\b(?:not|if|maybe|about|around|had|would|don't|didn't|need|want)\b", prefix):
                continue
            values.add(int(m.group(1).replace(',', '')))
    if len(values) == 1:
        value = next(iter(values))
        return value if 0 <= value <= 1000000 else None
    if values or re.search(r'\b(?:souls|budget|net worth)\b', q):
        return None
    value = (context or {}).get('available_souls')
    return value if type(value) is int and 0 <= value <= 1000000 else None


@dataclass(frozen=True)
class ConstraintResult:
    plan: QueryPlan
    warnings: tuple[str, ...]


def validate_constraints(question, plan, grounder, trusted_context=None):
    matches = grounder.match(question)
    warnings = []
    intents = list(plan.intents)
    budget = validated_budget(question, trusted_context)
    if budget != plan.budget:
        warnings.append('Budget replaced with explicitly supported spending evidence (or unknown).')
    changes = {'budget': budget}
    # Only correct single-entity, unambiguous information requests.
    if len(matches) == 1 and re.match(r'\s*(?:what does|how does|what is)\b', question, re.I) and not (set(intents) & BUILD):
        match = matches[0]
        kind, name = match['kind'], match['name']
        mapping = {'hero': (QueryIntent.HERO_INFORMATION, 'referenced_heroes'), 'ability': (QueryIntent.ABILITY_INFORMATION, 'referenced_abilities'), 'item': (QueryIntent.ITEM_INFORMATION, 'referenced_items')}
        if kind in mapping:
            intent, field = mapping[kind]
            intents = [intent]
            changes.update(referenced_heroes=(), referenced_items=(), referenced_abilities=())
            changes[field] = (name,)
    purchase = bool(re.search(r'\b(?:what|which)\b[^.!?]{0,80}\b(?:buy|build|purchase)\b', question, re.I))
    if purchase and not set(intents) & BUILD:
        intents = [i for i in intents if i not in INFO and i != QueryIntent.UNKNOWN]
        intents.append(QueryIntent.BUILD_RECOMMENDATION)
    if purchase and plan.opponent_heroes and QueryIntent.COUNTER_BUILD not in intents:
        intents = [QueryIntent.COUNTER_BUILD] + [i for i in intents if i != QueryIntent.UNKNOWN]
    changes['intents'] = tuple(dict.fromkeys(intents))[:5]
    corrected = replace(plan, **changes)
    import json
    corrected = validate_query_plan(json.loads(json.dumps(corrected.to_dict())))
    return ConstraintResult(corrected, tuple(warnings))
