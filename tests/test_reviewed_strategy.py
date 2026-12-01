import unittest,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'data/knowledge/strategy/reviewed'
class ReviewedCorpusTests(unittest.TestCase):
 def setUp(self):
  self.records=json.loads((ROOT/'corpus.json').read_text(encoding='utf-8'))['records'];self.decisions=json.loads((ROOT/'decisions.json').read_text(encoding='utf-8'))
 def test_counts(self):
  self.assertEqual(len(self.decisions),218);self.assertEqual(len(self.records),49)
 def test_unique(self):
  self.assertEqual(len({r['id'] for r in self.records}),len(self.records))
 def test_approval(self):
  d={x['id']:x for x in self.decisions if x['status']=='approved'};self.assertEqual(set(d),{r['id'] for r in self.records})
  for r in self.records:
   self.assertEqual(r['original_fingerprint'],d[r['id']]['fingerprint']);self.assertEqual(r['text'],d[r['id']]['text'])
 def test_patch(self):
  for r in self.records:
   self.assertIs(r['patch_verified'],False);self.assertIs(r['patch_sensitive'],True);self.assertEqual(r['review_status'],'approved');self.assertFalse(re.search(r'\d',r['text']));self.assertEqual(r['conditions'],[])
 def test_provenance(self):
  for r in self.records:
   self.assertTrue(r['evidence']);self.assertRegex(r['source_sha256'],r'^[a-f0-9]{64}$');self.assertTrue(r['source_url'].startswith('https://deadlock.wiki/'))
 def test_categories(self):
  self.assertEqual(len({r['category'] for r in self.records}),10)
if __name__=='__main__':unittest.main()
