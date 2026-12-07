import sys, unittest, tempfile, sqlite3
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.context_evidence import ContextFact, ContextSnapshot, Source
from aura.knowledge.entity_grounding import EntityResolver
from aura.knowledge.grounded_router import GroundedRouter,reconcile
from contextlib import closing
class Tests(unittest.TestCase):
 def setUp(self):
    t = tempfile.TemporaryDirectory()
    self.addCleanup(t.cleanup)
    p = Path(t.name) / 'db'

    with closing(sqlite3.connect(p)) as db:
        db.executescript("""
            CREATE TABLE heroes(id,name,class_name);

            CREATE TABLE items(
                id,name,class_name,shop_eligible
            );

            CREATE TABLE hero_abilities(hero_id,ability_id);

            INSERT INTO heroes
            VALUES(1,'Infernus','hero_infernus');
        """)
        db.commit()

    self.r = EntityResolver(p)
 def f(self,k,v,i,source=Source.USER,at=9.8,session='m',continuity=1): return ContextFact(k,v,source,at,session,continuity,i)
 def snap(self,*f): return ContextSnapshot('m',1,10.,f)
 def route(self,intent,q,*f):
  c=SimpleNamespace(classify=lambda q:{'intents':[intent],'urgency':2})
  s=SimpleNamespace(search=lambda *a,**k:{'records':[{'id':'s1'}],'warnings':[]})
  r=SimpleNamespace(get_abilities=lambda h:SimpleNamespace(evidence=[]))
  return GroundedRouter(c,self.r,r,s).route(q,self.snap(*f))
 def test_health(self):
  x=reconcile(self.snap(self.f('health_fraction',.25,'a'),self.f('health_fraction',.238,'b',Source.COMPUTER_VISION),self.f('health_fraction',.6,'c',Source.VISION_MODEL,6.8)),self.r); self.assertEqual(x['health_fraction']['value'],.238)
 def test_conflict(self):
  x=reconcile(self.snap(self.f('health_fraction',.25,'a'),self.f('health_fraction',.6,'b',Source.COMPUTER_VISION)),self.r); self.assertEqual(x['health_fraction']['status'],'conflicting')
 def test_budget(self):
  x=self.route('build','What should I buy?',self.f('net_worth',12000,'a')); self.assertIn('available_souls',x['missing']); self.assertNotIn('available_souls',x['known'])
 def test_zero(self): self.assertEqual(self.route('build','Buy?',self.f('available_souls',0,'a'))['known']['available_souls'],0)
 def test_candidate(self): self.assertNotIn('player_hero',self.route('build','Buy?',self.f('player_hero','Infernuss','a'))['known'])
 def test_canonical(self): self.assertEqual(self.route('build','Buy?',self.f('player_hero','infernus','a'))['known']['player_hero'],'Infernus')
 def test_continuity(self): self.assertNotIn('health_fraction',self.route('engagement','Fight?',self.f('health_fraction',.5,'a',continuity=2))['known'])
 def test_emergency(self):
  x=self.route('emergency_survival','Help'); self.assertEqual(x['strategic'],[]); self.assertEqual(x['classification']['temporal'],'current_reported')
 def test_compare(self): self.assertEqual(self.route('objective_commitment','Should we contest Mid Boss or keep farming?')['intents'],['objective_contest','economy'])
 def test_domain(self): self.assertEqual(self.route('out_of_domain','Cake')['strategic'],[])
if __name__=='__main__': unittest.main()
