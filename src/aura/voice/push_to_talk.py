"""Hold H to record one request. Never intercept or inject keyboard input."""
from dataclasses import replace
import ctypes
import time

import sounddevice as sd

from aura.perception.deadlock_detector import DeadlockDetector
from aura.voice.speech_listener import SpeechListener


def h_down():
    return bool(ctypes.windll.user32.GetAsyncKeyState(ord("H")) & 0x8000)


class PushToTalkListener(SpeechListener):
    def listen(self, *, held=h_down, on_press=lambda: None, stopped=lambda: False):
        foreground = DeadlockDetector().is_foreground
        cfg = self.config
        def wait_for_release():
            while self.running and not stopped() and held():
                time.sleep(.01)

        self.running = True
        try:
            print("Ready. In Deadlock, hold H to talk, release to send. Ctrl+C to quit.", flush=True)
            while self.running and not stopped():
                if not held():
                    time.sleep(.01)
                    continue
                if not foreground():
                    # A press begun elsewhere cannot carry into the game.
                    wait_for_release()
                    continue
                on_press()
                self._reset_segmentation()
                if not foreground():
                    wait_for_release()
                    continue
                last_voice = None
                failed = False
                lost_focus = False
                with sd.InputStream(samplerate=cfg.sample_rate, blocksize=cfg.block_size,
                                    device=cfg.device, channels=1, dtype="float32",
                                    latency="low") as stream:
                    self.active = True
                    self.started_at = time.monotonic()
                    print("Listening...", flush=True)
                    while self.running and not stopped() and held():
                        if not foreground():
                            lost_focus = True
                            break
                        if len(self.frames) >= self.maximum_blocks:
                            failed = True
                            break
                        data, overflow = stream.read(cfg.block_size)
                        if overflow:
                            self.stream_errors += 1
                            failed = True
                            break
                        block = data[:, 0].copy()
                        probability = self._probability(block)
                        self.frames.append(block)
                        self.probabilities.append(probability)
                        if probability >= cfg.start_threshold:
                            self.speech_count += 1
                            last_voice = time.monotonic()
                if stopped() or not self.running:
                    break
                if lost_focus or not foreground():
                    self.rejected_utterances += 1
                    self._reset_segmentation()
                    print("Deadlock lost focus. Recording discarded.", flush=True)
                    wait_for_release()
                    continue
                if failed:
                    self.rejected_utterances += 1
                    self._reset_segmentation()
                    print("Audio interrupted or over 30 seconds. Release H and retry.", flush=True)
                    wait_for_release()
                    continue
                utterance = self._finish("key_release")
                if utterance is None:
                    print("No clear speech. Hold H and try again.", flush=True)
                else:
                    print("Processing...", flush=True)
                    yield replace(utterance, last_voice_block_at=last_voice)
        finally:
            self.running = False
            self._reset_segmentation()
