from test_strategy_retrieval import PATH, Fake, StrategyRetriever
import unittest,tempfile,json
from pathlib import Path
class CacheTests(unittest.TestCase):
    def test_cache(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'cache.json'
            def make(identity='digest',path=PATH): return StrategyRetriever(path,Fake(),cache_path=p,model_identity=identity)
            r=make();r.prepare();self.assertEqual(r.cache_status,'written');self.assertEqual(len(r.inference_metrics),4)
            r=make();r.prepare();self.assertEqual(r.cache_status,'hit');self.assertEqual(r.inference_metrics,[])
            r=make('other');r.prepare();self.assertEqual(r.cache_status,'written')
            p.write_text('broken');r=make();r.prepare();self.assertEqual(r.cache_status,'written')
            data=json.loads(PATH.read_text());data['records'][0]['text']+=' Changed.';q=Path(d)/'corpus.json';q.write_text(json.dumps(data));r=make(path=q);r.prepare();self.assertEqual(r.cache_status,'written')
    def test_no_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'cache.json';r=StrategyRetriever(PATH,Fake(),cache_path=p);r.prepare();self.assertFalse(p.exists())
    def test_metrics(self):
        r=StrategyRetriever(PATH,Fake());r.prepare();x=r.search('Parry');self.assertEqual(len(x['inference_metrics']),1);self.assertGreaterEqual(x['ranking_ms'],0)
    def test_farm(self):
        r=StrategyRetriever(PATH);self.assertIn('Farming',[x['subject'] for x in r.search('How should I farm efficiently?',categories=('economy',),semantic=False)['records']])
if __name__=='__main__':unittest.main()
