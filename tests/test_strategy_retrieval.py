import unittest, sys, json, tempfile
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.strategy_retrieval import StrategyRetriever
PATH=Path('data/knowledge/strategy/reviewed/corpus.json')
class Fake:
    def embed(self,model,input): return SimpleNamespace(embeddings=[[1.,0.] for _ in input])
class Tests(unittest.TestCase):
    def setUp(self): self.r=StrategyRetriever(PATH)
    def test_count(self): self.assertEqual(len(self.r.rows),49)
    def test_subject(self): self.assertEqual(self.r.search('Parry',semantic=False)['records'][0]['subject'],'Parry')
    def test_unknown(self): self.assertEqual(self.r.search('xyzzy',semantic=False)['records'],[])
    def test_patch(self): self.assertTrue(all(x['patch_verified'] is False and 'evidence' not in x for x in self.r.rows))
    def test_limit(self): self.assertLessEqual(len(self.r.search('lane',limit=2,semantic=False)['records']),2)
    def test_fallback(self): self.assertEqual(self.r.search('Parry')['mode'],'lexical'); self.assertTrue(self.r.search('Parry')['warnings'])
    def test_hybrid(self):
        r=StrategyRetriever(PATH,Fake()); self.assertEqual(r.search('Parry')['mode'],'hybrid')
    def test_pending(self):
        data=json.loads(PATH.read_text(encoding='utf-8')); data['records'][0]['review_status']='pending'
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'corpus.json'; p.write_text(json.dumps(data)); self.assertEqual(len(StrategyRetriever(p).rows),48)
if __name__=='__main__': unittest.main()
