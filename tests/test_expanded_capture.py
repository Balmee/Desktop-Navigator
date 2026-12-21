"""Local replay regressions for the expanded 1080p captures."""
import json
from pathlib import Path
import unittest

from PIL import Image
from aura.perception.adaptive_health_estimator import AdaptiveHealthEstimator
from aura.perception.equipment import EquipmentReader

ROOT = Path("data/perception")


@unittest.skipUnless((ROOT / "board-v3.json").exists(), "requires local expanded profile")
class ExpandedCaptureTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((ROOT / "splits/expanded-v1.json").read_bytes())

    def frame(self, session, index):
        with Image.open(ROOT / "raw" / session / f"{index:06}.webp") as image:
            return image.convert("RGB")

    def test_green_scene(self):
        estimator = AdaptiveHealthEstimator()
        result = estimator.estimate(self.frame(self.plan["train"][3], 94))
        self.assertAlmostEqual(result["health_fraction"], 1137/2744, delta=.02)

    def test_respawn(self):
        estimator = AdaptiveHealthEstimator()
        session = self.plan["train"][0]
        for i in range(195, 200):
            self.assertFalse(estimator.estimate(self.frame(session, i))["detected"])
        self.assertGreater(estimator.estimate(self.frame(session, 200))["health_fraction"], .95)

    def test_low_health_resumes(self):
        estimator = AdaptiveHealthEstimator()
        session = self.plan["train"][0]
        for i in range(195, 198):
            estimator.estimate(self.frame(session, i))
        low = self.frame(session, 124)
        self.assertFalse(estimator.estimate(low)["detected"])
        self.assertAlmostEqual(estimator.estimate(low)["health_fraction"], 101/867, delta=.03)

    def test_shifted_scoreboard(self):
        reader = EquipmentReader("Haze", ROOT / "board-v3.json")
        for i in (103,104):
            reader.observe(self.frame(self.plan["train"][3], i), True, i*.5, i)
        items = reader.snapshot(52)
        self.assertEqual(len(items), 117)
        self.assertEqual({x["hero"] for x in items if x["role"] == "self"}, {"Haze"})

    def test_obscured_player(self):
        reader = EquipmentReader("Shiv", ROOT / "board-v3.json")
        for i in (48,49):
            reader.observe(self.frame(self.plan["test"][0], i), True, i*.5, i)
        self.assertFalse(reader.snapshot(24.5))
