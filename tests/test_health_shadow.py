"""Offline tests for the C7 harness. Never reads the desktop."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
import json

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import health_shadow as shadow


def ready(pid=1):
    return dict(ready_for_observation=True,active_window=dict(pid=pid,hwnd=2))


class TestShadow(unittest.TestCase):
    def test_background(self):
        observer = Mock()
        observer.detector.get_status.return_value = dict(ready_for_observation=False)
        self.assertEqual(shadow.capture(observer,Mock())[1],"not_foreground")
        observer.capture_game_window.assert_not_called()

    def test_focus_change(self):
        observer = Mock()
        observer.detector.get_status.side_effect = [ready(),ready(3)]
        self.assertEqual(shadow.capture(observer,Mock())[1],"focus_changed")

    def test_tab_change(self):
        observer = Mock()
        observer.detector.get_status.return_value = ready()
        observer.capture_game_window.return_value = Image.new("RGB",(1920,1080))
        self.assertEqual(shadow.capture(observer,Mock(side_effect=[True,False]))[1],"tab_changed")

    def test_guarded_healing(self):
        pair = shadow.Pair()
        image = Image.new("RGB",(1920,1080),"green")
        self.assertEqual(pair.adjust(image,.1,1),(.1,"low"))
        self.assertEqual(pair.adjust(image,.2,2),(.2,"borderline"))
        image.paste((0,255,0),(510,640,600,713))
        self.assertAlmostEqual(pair.adjust(image,.32,3)[0],.365)
        self.assertEqual(pair.adjust(image,None,4),(None,"unknown"))
        self.assertEqual(pair.adjust(image,.5,5),(.5,"normal"))
        self.assertEqual(pair.adjust(image,.7,10),(.7,"normal"))

    def test_full_loop_with_recorded_frame(self):
        observer = Mock()
        observer.detector.get_status.return_value = ready()
        with Image.open(shadow.BEBOP/"000091.webp") as image:
            observer.capture_game_window.return_value = image.convert("RGB")
        with TemporaryDirectory() as tmp, patch.object(shadow,"OUT",Path(tmp)), \
             patch("aura.perception.deadlock_observer.DeadlockObserver",return_value=observer), \
             patch("aura.perception.equipment.tab_down",return_value=False):
            shadow.live(1,2,"cpu")
            folder = next(Path(tmp).iterdir())
            event = json.loads((folder/"events.jsonl").read_text().splitlines()[0])
            self.assertEqual(event["status"],"low")
            self.assertIsNone(event["classical"])
            with Image.open(folder/event["crop"]) as crop:
                self.assertEqual(crop.size,(200,300))


if __name__ == "__main__":
    unittest.main()
