import unittest, tempfile, json
from pathlib import Path
from types import SimpleNamespace
from aura.knowledge.strategy_acquisition_v2 import chunks,validate_row,extract

class Tests(unittest.TestCase):
    def setUp(self):
        self.source='Lane troopers provide\n income for item purchases.'
        self.row=dict(category='economy',kind='mechanic',subject='Lane troopers',text='Lane troopers provide income.',evidence='Lane troopers provide income for item purchases.',conditions=[])
    def validate(self,row=None): return validate_row(row or self.row,self.source,'https://example.org/guide','hash',0)
    def test_whitespace(self): self.assertEqual(self.validate()['evidence'],self.source)
    def test_fabricated(self):
        with self.assertRaises(ValueError): self.validate(dict(self.row,evidence='Lane troopers provide gold for item purchases.'))
    def test_subject(self):
        with self.assertRaises(ValueError): self.validate(dict(self.row,subject=''))
    def test_conditions(self):
        with self.assertRaises(ValueError): self.validate(dict(self.row,conditions='invalid'))
    def test_patch(self):
        r=self.validate(); self.assertFalse(r['patch_verified']); self.assertEqual(r['review_status'],'pending')
    def test_chunks(self):
        text=('A paragraph with words.\n\n'*100); parts=list(chunks(text,200)); self.assertEqual(''.join(parts),text); self.assertTrue(all(len(p)<=200 for p in parts))
    def run_fake(self,responses):
        class Client:
            def chat(self,**kwargs): return SimpleNamespace(message=SimpleNamespace(content=json.dumps(next(responses))))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'source.txt'; p.write_text(self.source,encoding='utf-8'); return extract(p,'https://example.org/guide',Client())
    def test_retry(self):
        bad=dict(self.row,evidence='Fabricated supporting source sentence.')
        r=self.run_fake(iter([{'records':[self.row,bad]},{'records':[self.row]}])); self.assertTrue(r['complete']); self.assertEqual(len(r['records']),1); self.assertEqual(len(r['diagnostics']),2)
    def test_partial(self):
        bad=dict(self.row,evidence='Fabricated supporting source sentence.')
        r=self.run_fake(iter([{'records':[self.row,bad]},{'records':[bad]}])); self.assertFalse(r['complete']); self.assertEqual(len(r['records']),1)
    def test_empty_retry(self):
        bad=dict(self.row,evidence='Fabricated supporting source sentence.')
        r=self.run_fake(iter([{'records':[bad]},{'records':[]} ])); self.assertFalse(r['complete'])
    def test_stable_id(self): self.assertEqual(self.validate()['id'],self.validate()['id'])
if __name__=='__main__': unittest.main()
