import sys, unittest, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.context_evidence import ContextFact, ContextSnapshot, Source, Status

def fact(field='health_fraction',value=.25,**kw):
    return ContextFact(**dict(dict(field=field,value=value,source=Source.USER,observed_at=10.,session_id='match1',continuity_id=1,evidence_id='e1'),**kw))
def snap(*facts,now=10.5,session='match1',continuity=1):
    return ContextSnapshot(session,continuity,now,facts).inspect()
class Tests(unittest.TestCase):
    def test_current(self): self.assertEqual(snap(fact())['health_fraction']['value'],.25)
    def test_missing(self): self.assertIsNone(snap()['available_souls']['value'])
    def test_stale(self): self.assertEqual(snap(fact(),now=11)['health_fraction']['evidence'][0]['status'],'stale')
    def test_future(self): self.assertIsNone(snap(fact(),now=9)['health_fraction']['value'])
    def test_session(self): self.assertIsNone(snap(fact(),session='match2')['health_fraction']['value'])
    def test_continuity(self): self.assertIsNone(snap(fact(),continuity=2)['health_fraction']['value'])
    def test_historical(self): self.assertIsNone(snap(fact(historical=True))['health_fraction']['value'])
    def test_conflict(self): self.assertEqual(snap(fact(),fact(value=.5,evidence_id='e2'))['health_fraction']['status'],'conflicting')
    def test_agreement(self): self.assertEqual(snap(fact(),fact(evidence_id='e2'))['health_fraction']['value'],.25)
    def test_budget(self): self.assertIsNone(snap(fact('net_worth',12000))['available_souls']['value'])
    def test_zero(self): self.assertEqual(snap(fact('available_souls',0))['available_souls']['value'],0)
    def test_invalid(self):
        for field,value in [('health_fraction',float('nan')),('health_fraction',1.1),('available_souls',True),('owned_items',[])]:
            with self.assertRaises(ValueError): fact(field,value)
    def test_duplicate(self):
        with self.assertRaises(ValueError): snap(fact(),fact())
    def test_json(self): json.dumps(snap(fact()),allow_nan=False)
if __name__=='__main__': unittest.main()
