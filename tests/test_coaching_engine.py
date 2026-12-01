import unittest,time
from types import SimpleNamespace
from aura.knowledge.coaching_engine import CoachingEngine
from aura.knowledge.response_renderer import render_response,role_context
from aura.knowledge.query_plan import QueryPlan,QueryIntent

class Tests(unittest.TestCase):
    def test_build_render(self):
        p=QueryPlan(intents=(QueryIntent.BUILD_RECOMMENDATION,),budget=800)
        r={'recommendations':[{'item':'A','cost':800},{'item':'B','cost':800}],'advice':[{'text':'Buy C'}]}
        t=render_response(r,p,[],'build'); self.assertIn('A (800 souls) or B',t); self.assertNotIn('Buy C',t)
    def test_role(self):
        p=QueryPlan(intents=(QueryIntent.MATCHUP_STRATEGY,),player_hero='Abrams',opponent_heroes=('Infernus',))
        e=[{'entity_type':'hero','name':'Infernus','data':{'id':1}},{'entity_type':'ability','name':'Flame Dash','data':{'hero_id':1}}]
        self.assertEqual(role_context(p,e)['abilities'][0]['role'],'opponent')
        with self.assertRaises(ValueError): render_response({'advice':[{'text':'Use Flame Dash'}]},p,e,'matchup')
    def test_tactical(self):
        r=SimpleNamespace(reason=lambda *args:{'success':True,'mode':'combat','response':{'advice':[{'text':'Seek cover if available.'}]}})
        engine=CoachingEngine(None,None,None,r)
        args=dict(health_fraction=.2,observed_at=time.monotonic(),continuity_id=1,current_continuity_id=1,observation_available=True)
        self.assertTrue(engine.tactical(**args)['success'])
        self.assertFalse(engine.tactical(**{**args,'current_continuity_id':2})['success'])
        self.assertFalse(engine.tactical(**{**args,'observed_at':time.monotonic()-2})['success'])
        self.assertFalse(engine.tactical(**{**args,'health_fraction':float('nan')})['success'])
if __name__=='__main__': unittest.main()
