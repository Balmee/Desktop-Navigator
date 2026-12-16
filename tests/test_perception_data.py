import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from PIL import Image
from perception_data import capture


def status(active=True, hwnd=1):
    return dict(ready_for_observation=active,active_window=dict(hwnd=hwnd,pid=123))


class CollectorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)/'session'
        self.observer = Mock()
        self.observer.capture_game_window.return_value = Image.new('RGB',(320,200))

    def sample(self, *states):
        self.observer.detector.get_status.side_effect = states
        return capture(self.observer,self.folder,0,'full','Infernus')

    def test_tab_transition(self):
        self.observer.detector.get_status.return_value=status()
        for sequence,expected in [([False,True],False),([True,True],True)]:
            key=Mock(side_effect=sequence)
            self.assertEqual(capture(self.observer,self.folder,0,'shop','Infernus',key),expected)
        self.assertTrue(json.loads((self.folder/'000000.json').read_bytes())['tab_held'])

    def test_background(self):
        self.assertFalse(self.sample(status(False)))
        self.observer.capture_game_window.assert_not_called()
        self.assertFalse(self.folder.exists())

    def test_focus_loss(self):
        self.assertFalse(self.sample(status(),status(False)))
        self.assertFalse(self.sample(status(),status(hwnd=2)))
        self.assertFalse(self.folder.exists())

    def test_image_sidecar(self):
        self.assertTrue(self.sample(status(),status()))
        meta=json.loads((self.folder/'000000.json').read_bytes())
        with Image.open(self.folder/meta['image']) as frame:
            self.assertEqual(frame.size,(meta['width'],meta['height']))


if __name__ == '__main__':
    unittest.main()
