import sys, tempfile, sqlite3, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.entity_grounding import EntityResolver
from aura.knowledge.context_evidence import ContextFact, Source

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name)/'db.sqlite'
        with sqlite3.connect(p) as db:
            db.executescript("""CREATE TABLE heroes(id,name,class_name); CREATE TABLE items(id,name,class_name,shop_eligible); CREATE TABLE hero_abilities(hero_id,ability_id);
            INSERT INTO heroes VALUES(1,'Infernus','hero_infernus'),(2,'Abrams','hero_abrams');
            INSERT INTO items VALUES(10,'Extended Magazine','upgrade_mag',1),(11,'Afterburn','ability_afterburn',0),(12,'Shared','ability_shared1',0),(13,'Shared','ability_shared2',0);
            INSERT INTO hero_abilities VALUES(1,11),(1,12),(2,13);""")
        self.r=EntityResolver(p)
    def test_exact(self): self.assertEqual(self.r.resolve('Infernus','hero').entity.id,1)
    def test_normalised(self): self.assertEqual(self.r.resolve('extended magazine','item').status,'normalised')
    def test_fuzzy(self):
        r=self.r.resolve('in furnace','hero'); self.assertEqual(r.status,'candidate'); self.assertIsNone(r.entity)
    def test_unknown(self): self.assertEqual(self.r.resolve('xyzzy','hero').status,'unknown')
    def test_owner(self): self.assertEqual(self.r.resolve('Afterburn','ability').entity.owners,((1,'Infernus'),))
    def test_wrong_owner(self): self.assertIsNone(self.r.resolve('Afterburn','ability',owner_id=2).entity)
    def test_ambiguous(self): self.assertEqual(self.r.resolve('Shared','ability').status,'ambiguous')
    def test_owner_disambiguates(self): self.assertEqual(self.r.resolve('Shared','ability',owner_id=2).entity.id,13)
    def test_not_shop(self): self.assertIsNone(self.r.resolve('Afterburn','item').entity)
    def test_objective(self): self.assertEqual(self.r.resolve('midboss','objective').entity.name,'Mid Boss')
    def fact(self,value): return ContextFact('player_hero',value,Source.USER,1.,'match',1,'e1')
    def test_fact(self):
        f=self.fact('infernus'); g,results=self.r.ground_fact(f); self.assertEqual(g.value,'Infernus'); self.assertEqual(g.evidence_id,f.evidence_id); self.assertEqual(results[0].original,f.value)
    def test_candidate_not_fact(self): self.assertIsNone(self.r.ground_fact(self.fact('in furnace'))[0])
if __name__=='__main__': unittest.main()
