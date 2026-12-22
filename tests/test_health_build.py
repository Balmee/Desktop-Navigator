"""Tests use disposable synthetic labels and captures only."""
import sys
import tempfile
from pathlib import Path
import unittest

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from build_health import build, read, write, validate, digest


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = dict(train=["a"],val=[],test=[])
        self.sample("a")

    def sample(self, session, frame="000000", color="red"):
        path = self.root/"raw"/session/(frame+".webp")
        path.parent.mkdir(parents=True,exist_ok=True)
        Image.new("RGB",(64,64),color).save(path,lossless=True)
        write(path.with_suffix(".json"),dict(session=session,frame=int(frame),image=path.name,
              source="foreground_deadlock",width=64,height=64))
        labels=self.root/"annotations"/(session+".json")
        obj=read(labels) if labels.exists() else dict(session=session,frames={},size=[64,64],roi=[0,0,1,1])
        obj["frames"][frame]=dict(state="visible",current=40,maximum=80,reviewer="fixture",sha256=digest(path))
        write(labels,obj)

    def test_validation(self):
        for state,cur,maximum in [('visible',81,80),('visible',1,None),('unknown',1,2),('visible',0,0)]:
            with self.assertRaises(ValueError):
                validate(dict(state=state,current=cur,maximum=maximum,reviewer='test'))
        self.assertIsNone(validate(dict(state="absent",current=None,maximum=None,reviewer="test")))

    def test_freeze_and_rebuild(self):
        first=build(self.root,'one',self.plan)
        second=build(self.root,'two',self.plan)
        self.assertEqual(read(first/'hashes.json'),read(second/'hashes.json'))
        with self.assertRaises(FileExistsError):
            build(self.root,'one',self.plan)

    def test_duplicate(self):
        self.sample('a','000001')
        output=build(self.root,'one',self.plan)
        self.assertEqual(len(read(output/'train.json')),1)

    def test_reviewed_only_requires_explicit_opt_in(self):
        self.sample("a", "000001", "blue")
        path = self.root/"annotations/a.json"
        labels = read(path)
        del labels["frames"]["000001"]
        write(path, labels)
        with self.assertRaisesRegex(ValueError, "Missing"):
            build(self.root, "strict", self.plan)
        out = build(self.root, "partial", self.plan, reviewed_only=True)
        self.assertEqual([r["frame"] for r in read(out/"train.json")], ["000000"])
        write(self.root/"health_exclusions.json", {"a": "spectator"})
        with self.assertRaisesRegex(ValueError, "Excluded"):
            build(self.root, "excluded", self.plan, reviewed_only=True)

    def test_split_leakage(self):
        with self.assertRaisesRegex(ValueError,'session'):
            build(self.root,'bad',dict(self.plan,test=['a']))
        self.sample('b')
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            build(self.root,'bad',dict(self.plan,val=['b']))

    def test_modified_raw(self):
        path=next((self.root/'raw/a').glob('*.webp'))
        path.write_bytes(path.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError,'Source'):
            build(self.root,'bad',self.plan)

    def test_loader_masks(self):
        import torch
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        from aura.perception.learned.health_dataset import HealthDataset, health_loader
        self.sample('a','000001','blue')
        labels=self.root/'annotations/a.json'
        obj=read(labels)
        obj['frames']['000000'].update(state='unknown',current=None,maximum=None)
        obj['frames']['000001'].update(state='absent',current=None,maximum=None)
        write(labels,obj)
        folder=build(self.root,'mask',self.plan)
        data=HealthDataset(folder)
        self.assertFalse(data[0]['visibility_valid'])
        self.assertTrue(data[1]['visibility_valid'])
        self.assertFalse(data[1]['fraction_valid'])
        with self.assertRaises(ValueError):
            health_loader(folder,'test')
        with self.assertRaises(ValueError):
            HealthDataset(folder,'val',True)
        (folder/data.rows[0]['crop']).write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            HealthDataset(folder)


if __name__ == '__main__':
    unittest.main()
