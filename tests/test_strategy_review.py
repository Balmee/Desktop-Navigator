import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.strategy_review import screen,export_approved

def row(i='a',text='Shield regenerates at 5 HP.',evidence='Shield regenerates at 5 HP.'):
    return dict(id=i,text=text,evidence=evidence,subject='Shield',conditions=[],source_url='https://example.org',source_sha256='abc',patch_verified=False,numerical_claim=True,kind='mechanic',category='objectives')
def queue(*rows): return screen([dict(schema_version=2,source_url='https://example.org',source_sha256='abc',records=rows)])
class Tests(unittest.TestCase):
    def test_pending(self): self.assertEqual(queue(row())[0]['status'],'needs_review')
    def test_numbers(self): self.assertIn('numbers_outside_excerpt',queue(row(text='Shield regenerates at 8 HP.'))[0]['flags'])
    def test_duplicate(self): self.assertEqual(queue(row(),row('b'))[0]['related'][0]['relation'],'exact_duplicate_candidate')
    def test_incomplete(self): self.assertIn('possible_incomplete_statement',queue(row(text='Shield regenerates at'))[0]['flags'])
    def test_no_autoapproval(self): self.assertEqual(export_approved(queue(row()),[])['records'],[])
    def test_stale(self):
        with self.assertRaises(ValueError): export_approved(queue(row()),[dict(id='a',fingerprint='wrong')])
    def test_approval(self):
        q=queue(row()); d=dict(id='a',fingerprint=q[0]['fingerprint'],status='approved',reason='Reviewed excerpt',text=row()['text'],kind='mechanic',category='objectives'); self.assertFalse(export_approved(q,[d])['records'][0]['patch_verified'])
if __name__=='__main__': unittest.main()
