"""Small auditable constraint layer; no network or model calls."""
import re

RULES = (
    {'id':'walker.parry','target':'Walker','action':'parry','allowed':False,
     'source':'user gameplay correction, 2026-12-08','patch_verified':False},
    {'id':'guardian.melee.parry','target':'Guardian','action':'parry','allowed':True,
     'condition':'melee attack only','source':'user gameplay correction, 2026-12-08','patch_verified':False},
)

def objective_constraints(question, known):
    text=question+' '+str(known.get('objective',''))
    return [r for r in RULES if re.search(r'\b'+r['target']+r'\b',text,re.I)]

class MechanicsGuard:
    def __init__(self,resolver):
        self.abilities=[]
        for entity,_ in resolver.rows['ability']:
            if entity.name:
                self.abilities.append((re.compile(r'(?<!\w)'+re.escape(entity.name)+r'(?!\w)',re.I),entity.name,{n.casefold() for _,n in entity.owners}))
    def validate(self, advice, question, known, tactical):
        rules=objective_constraints(question,known)
        # Conservative: do not allow any parry wording in Walker combat advice,
        # including pronouns and mixed Guardian/Walker comparisons.
        if any(not r['allowed'] for r in rules) and re.search(r'\bparr(?:y\w*|ied|ies)\b',advice,re.I):
            raise ValueError('Walker parry constraint')
        if not tactical:
            player=str(known.get('player_hero','')).casefold()
            for pattern,name,owners in self.abilities:
                if player not in owners and re.search(r'\b(?:use|cast|activate|trigger|deploy)\s+(?:your\s+)?'+re.escape(name)+r'(?!\w)',advice,re.I):
                    raise ValueError('Unowned ability activation: '+name)
        if tactical:
            # No named abilities in fast combat advice: readiness is unobserved.
            if re.search(r'\bsmoke bomb\b',advice,re.I):
                raise ValueError('Unsupported ability: Smoke Bomb')
            for pattern,name,owners in self.abilities:
                if pattern.search(advice):
                    raise ValueError('Named ability in tactical advice: '+name)
        return [r['id'] for r in rules]
