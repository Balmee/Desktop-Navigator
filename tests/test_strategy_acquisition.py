import unittest
from aura.knowledge.strategy_acquisition import chunks,validate_candidates
class Tests(unittest.TestCase):
    def setUp(self):
        self.text='Lane troopers provide income for item purchases.'
        self.row={'category':'economy','kind':'mechanic','text':'Lane income funds items.','evidence':self.text}
    def validate(self): return validate_candidates({'records':[self.row]},self.text,'https://example.org/guide','hash',0)
    def test_valid(self): self.assertEqual(self.validate()[0]['review_status'],'pending')
    def test_patch(self): self.assertFalse(self.validate()[0]['patch_verified'])
    def test_fabricated_quote(self):
        self.row['evidence']='This quote was never in the document.'
        with self.assertRaises(ValueError): self.validate()
    def test_category(self):
        self.row['category']='invalid'
        with self.assertRaises(ValueError): self.validate()
    def test_chunks(self): self.assertEqual(''.join(chunks('a'*8000)), 'a'*8000)
    def test_stable_id(self): self.assertEqual(self.validate()[0]['id'],self.validate()[0]['id'])
if __name__=='__main__': unittest.main()
