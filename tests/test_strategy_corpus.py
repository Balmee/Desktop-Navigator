import unittest
import tempfile
import json
from pathlib import Path
from aura.knowledge.strategy_corpus import records,validate,export
class CorpusTests(unittest.TestCase):
    def test_seed(self):
        self.assertEqual(validate(records()),14)
    def test_duplicate(self):
        r=records()
        with self.assertRaises(ValueError): validate(r+r)
    def test_patch(self):
        r=records(); r[0]['patch_verified']=True
        with self.assertRaises(ValueError): validate(r)
    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            p=export(Path(d)/'seed.json')
            self.assertEqual(json.loads(p.read_text())['records'],records())
if __name__=='__main__': unittest.main()
