import unittest
from aura.knowledge.constraint_validator import validated_budget, validate_constraints
from aura.knowledge.query_plan import QueryPlan, QueryIntent as I

class Grounder:
    def match(self,q):
        return [{'kind':'item','name':'Extended Magazine'}] if 'Extended Magazine' in q else []

class Tests(unittest.TestCase):
    def test_budgets(self):
        for q, expected in [('I have 1,600 souls to spend',1600),('I have 12000 total net worth, but I don\'t know my available souls',None),('I have 12,000 net worth and 800 available souls',800),('What should I buy next?',None),('I only got 1,600 souls',1600),('I have 0 souls to spend',0),('I have 800 souls to spend or 1600 souls to spend',None),('If I had 800 souls to spend',None)]:
            with self.subTest(q=q): self.assertEqual(validated_budget(q),expected)
    def test_context(self):
        self.assertEqual(validated_budget('What should I buy?',{'available_souls':800}),800)
        self.assertIsNone(validated_budget('What should I buy?',{'available_souls':True}))
    def test_item(self):
        p=QueryPlan((I.ABILITY_INFORMATION,),referenced_abilities=('Extended Magazine',))
        r=validate_constraints('What does Extended Magazine do?',p,Grounder()).plan
        self.assertEqual(r.intents,(I.ITEM_INFORMATION,)); self.assertEqual(r.referenced_items,('Extended Magazine',)); self.assertFalse(r.referenced_abilities)
    def test_counter(self):
        p=QueryPlan((I.BUILD_RECOMMENDATION,),opponent_heroes=('Abrams',),budget=12000)
        r=validate_constraints('Against Abrams what should I buy? I have 1600 souls to spend.',p,Grounder()).plan
        self.assertIn(I.COUNTER_BUILD,r.intents); self.assertEqual(r.budget,1600)

if __name__=='__main__': unittest.main()
