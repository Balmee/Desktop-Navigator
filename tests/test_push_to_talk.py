import unittest
from unittest.mock import patch
import numpy as np
from aura.voice.push_to_talk import PushToTalkListener


class PushToTalkTests(unittest.TestCase):
    def setUp(self):
        focus = patch('aura.voice.push_to_talk.DeadlockDetector.is_foreground', return_value=True)
        self.focus = focus.start()
        self.addCleanup(focus.stop)
        self.listener = PushToTalkListener()
        mock = patch('aura.voice.push_to_talk.sd.InputStream')
        self.stream = mock.start()
        self.addCleanup(mock.stop)
        self.device = self.stream.return_value.__enter__.return_value
        self.device.read.return_value = (np.zeros((512, 1), dtype=np.float32), False)

    def test_pause_stays_in_one_request(self):
        probs = [1.] * 10 + [0.] * 40 + [1.] * 10
        keys = iter([False, True] + [True] * len(probs) + [False])
        with patch.object(self.listener, '_probability', side_effect=probs):
            session = self.listener.listen(held=keys.__next__)
            u = next(session)
            self.stream.return_value.__exit__.assert_called_once()
            self.assertEqual(u.completion_reason, 'key_release')
            self.assertEqual(len(u.audio), 512 * len(probs))
            session.close()

    def test_silent_tap(self):
        keys = iter([True, True, False])
        session = self.listener.listen(held=keys.__next__,
            stopped=lambda: self.listener.rejected_utterances > 0)
        self.assertEqual(list(session), [])
        self.assertEqual(self.listener.rejected_utterances, 1)

    def test_press_outside_game_requires_release(self):
        self.focus.side_effect = [False, True]
        keys = iter([True, True, False])
        def held():
            value = next(keys)
            if not value:
                self.listener.stop()
            return value
        self.assertEqual(list(self.listener.listen(held=held, on_press=lambda: self.fail("activated"))), [])
        self.stream.assert_not_called()

    def test_alt_tab_discards_speech(self):
        self.focus.side_effect = [True] * 12 + [False]
        keys = iter([True] * 12 + [False])
        with patch.object(self.listener, '_probability', return_value=1.0):
            session = self.listener.listen(held=keys.__next__,
                stopped=lambda: self.listener.rejected_utterances > 0)
            self.assertEqual(list(session), [])
        self.assertEqual(self.device.read.call_count, 10)
        self.assertEqual(self.listener.utterance_id, 0)
        self.stream.return_value.__exit__.assert_called_once()

    def test_idle(self):
        def idle():
            self.listener.stop()
            return False
        self.assertEqual(list(self.listener.listen(held=idle)), [])
        self.stream.assert_not_called()


if __name__ == '__main__':
    unittest.main()
