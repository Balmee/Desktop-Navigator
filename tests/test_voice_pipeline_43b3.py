"""Local speech pipeline smoke test. Simulated key and microphone, no speaker output."""
import json
from pathlib import Path
import sys
import time
import tempfile
import threading
import unittest
from unittest.mock import patch
import numpy as np
import run_fast_voice_b as runner
from aura.voice.push_to_talk import PushToTalkListener
from aura.voice.speech_synthesis import PiperSpeechSynthesizer


class VoicePipeline(unittest.TestCase):
    def test_audio_round_trip(self):
        voice = PiperSpeechSynthesizer()
        audio, rate = voice.synthesize('What can you see?')
        audio = audio.astype('float32') / 32768
        x = np.interp(np.arange(0, len(audio), rate/16000), np.arange(len(audio)), audio)
        blocks = np.pad(x, (0, 512-len(x)%512)).astype('float32').reshape(-1,512,1)
        original = PushToTalkListener.listen
        played = threading.Event()

        def simulated(listener, **kwargs):
            keys = iter([True]*(1+len(blocks))+[False])
            with patch('aura.voice.push_to_talk.DeadlockDetector.is_foreground', return_value=True),                     patch('sounddevice.InputStream') as stream:
                stream.return_value.__enter__.return_value.read.side_effect = [(b,False) for b in blocks]
                yield next(original(listener, held=keys.__next__, **kwargs))
                played.wait(8)
                time.sleep(.05)
                kwargs['stopped'].__self__.set()

        with tempfile.TemporaryDirectory() as tmp,                 patch.object(PushToTalkListener, 'listen', simulated),                 patch.object(sys, 'argv', ['test','--no-capture','--no-warmup']),                 patch.object(runner,'Path',side_effect=lambda name: Path(tmp) if str(name).startswith('data/validation') else Path(name)),                 patch('sounddevice.play') as play, patch('sounddevice.stop'),                 patch('sounddevice.wait', side_effect=played.set):
            runner.main()
            play.assert_called_once()
            report = json.loads(next(Path(tmp).glob('*/report.json')).read_bytes())
            self.assertEqual(report['summary']['completed_success'],1)
            row, = report['turns']
            self.assertEqual(row['outcome'],'played')
            self.assertEqual(row['mode'],'observation_status')
            self.assertLessEqual(row['utterance']['last_voice_block_at'],row['capture_end'])
            self.assertLessEqual(row['capture_end'],row['stt_start'])
            self.assertLessEqual(row['stt_end'],row['playback_submit'])


if __name__ == '__main__':
    unittest.main()
