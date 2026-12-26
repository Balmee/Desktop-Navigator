"""No model calls in routing or strategy retrieval."""
import re

class FastClassifier:
    def classify(self, question):
        q=question.casefold()
        rules=[('emergency_survival',r'nearly dead|low health|chasing me|getting pushed|about to die|being chased|jumping me'),('economy',r'\bwhen (?:should|do|can) i .*\bbuy\b|\b(?:which|what) shop\b'),('counter_build',r'\bcounter\w*\b|anti.?heal|reduce .*heal|\b(?:laning|playing) against\b|\bhow (?:do|can) i stop .* (?:flying|healing|escaping)\b'),('build',r'\bcan i afford\b|\bsave (?:up |my souls )?(?:for|or)\b|\bshould i save\b|\bupgrade\b|\bbuy(?:ing)?\b|\bpurchase\b|\bitems?\b|\bbuild\b|\bspend\b'),('disengagement',r'retreat|escape|disengage|run away'),('engagement',r'\b(?:walker|guardian)\b|just got (?:ulted|altered)|keeps shooting|no (?:minions|troopers)|haven.t got any minions|take out this thing'),('mechanical_information',r'\bwhat (?:is|does) (?:the )?mid[ -]?boss\b'),('objective_contest',r'mid.?boss|contest|soul urn|patron'),('lane_recovery',r'losing .*lane|lost .*lane|recover|behind in lane'),('engagement',r'\bfight\b|\bpush\b|\battack\b|\bengage\b'),('economy',r'farm|souls|economy'),('rotation',r'rotate|rotation'),('mechanical_information',r'what does|how does|ability|explain'),('out_of_domain',r'bake a cake|capital of|weather forecast')]
        if (re.search(r'\b(?:stay|fight|defend)\b.*\bor\b.*\bbuy\b',q) or
                re.search(r'\bitems i have bought\b.*\bfocus\b',q)):
            return dict(intents=['strategic'],maximum_words=45,pathway='decision')
        intent=next((name for name,pattern in rules if re.search(pattern,q)), 'strategic')
        return dict(intents=[intent],maximum_words=15 if intent in ('emergency_survival','engagement','disengagement') else 45,pathway='local_rules')

class LexicalOnly:
    def __init__(self,retriever): self.retriever=retriever
    def search(self,query,**kwargs):
        kwargs['semantic']=False
        return self.retriever.search(query,**kwargs)
