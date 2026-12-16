
from __future__ import annotations

import math
import queue
import time

from collections import deque
from dataclasses import dataclass
from typing import Iterator

import numpy as np
import sounddevice as sd
import torch

from silero_vad import load_silero_vad


@dataclass(frozen=True)
class SpeechListenerConfig:
    sample_rate: int = 16000
    block_size: int = 512

    device: int | None = None

    start_threshold: float = 0.50
    continuation_threshold: float = 0.35

    confirmation_ms: int = 96
    minimum_speech_ms: int = 256
    pre_roll_ms: int = 320
    silence_ms: int = 896

    maximum_utterance_seconds: float = 30.0

    queue_capacity: int = 128


@dataclass(frozen=True)
class SpeechUtterance:
    utterance_id: int
    audio: np.ndarray
    sample_rate: int

    started_at: float
    completed_at: float

    duration_seconds: float
    speech_seconds: float

    mean_speech_probability: float
    maximum_speech_probability: float

    peak_amplitude: float
    rms_amplitude: float

    completion_reason: str
    last_voice_block_at: float | None = None

    def metadata(self) -> dict:
        return {
            "last_voice_block_at": self.last_voice_block_at,
            "utterance_id": self.utterance_id,
            "sample_rate": self.sample_rate,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_seconds": self.duration_seconds,
            "speech_seconds": self.speech_seconds,
            "mean_speech_probability":
                self.mean_speech_probability,
            "maximum_speech_probability":
                self.maximum_speech_probability,
            "peak_amplitude": self.peak_amplitude,
            "rms_amplitude": self.rms_amplitude,
            "completion_reason": self.completion_reason,
        }


class SpeechListener:

    def __init__(
        self,
        config: SpeechListenerConfig | None = None,
    ):
        self.config = config or SpeechListenerConfig()

        if (
            self.config.sample_rate != 16000
            or self.config.block_size != 512
        ):
            raise ValueError(
                "This listener requires 16 kHz "
                "audio and 512-sample blocks."
            )

        if not (
            0 <= self.config.continuation_threshold
            <= self.config.start_threshold <= 1
        ):
            raise ValueError("Invalid VAD thresholds.")

        self.block_seconds = (
            self.config.block_size
            / self.config.sample_rate
        )

        self.confirmation_blocks = self._blocks(
            self.config.confirmation_ms
        )

        self.minimum_speech_blocks = self._blocks(
            self.config.minimum_speech_ms
        )

        self.pre_roll_blocks = self._blocks(
            self.config.pre_roll_ms
        )

        self.silence_blocks = self._blocks(
            self.config.silence_ms
        )

        self.maximum_blocks = math.ceil(
            self.config.maximum_utterance_seconds
            / self.block_seconds
        )

        self.model = load_silero_vad()
        self.model.eval()

        self.audio_queue = queue.Queue(
            maxsize=self.config.queue_capacity
        )

        self.pre_roll = deque(
            maxlen=(
                self.pre_roll_blocks
                + self.confirmation_blocks
            )
        )

        self.running = False
        self.utterance_id = 0

        self.dropped_blocks = 0
        self.stream_errors = 0
        self.processed_blocks = 0
        self.rejected_utterances = 0

        self.last_probability = 0.0
        self.total_vad_ms = 0.0

        self._reset_segmentation()

    def _blocks(self, milliseconds: int) -> int:
        return max(
            1,
            math.ceil(
                milliseconds
                / (self.block_seconds * 1000)
            ),
        )

    def _reset_segmentation(self):
        self.active = False
        self.confirmation_count = 0
        self.silence_count = 0
        self.speech_count = 0

        self.frames = []
        self.probabilities = []

        self.started_at = None
        self.pre_roll.clear()

        self.model.reset_states()

    def _audio_callback(
        self,
        indata,
        frames,
        time_info,
        status,
    ):
        if status:
            self.stream_errors += 1

        if frames != self.config.block_size:
            self.dropped_blocks += 1
            return

        block = indata[:, 0].copy()

        try:
            self.audio_queue.put_nowait(
                (time.monotonic(), block)
            )
        except queue.Full:
            self.dropped_blocks += 1

    def _probability(self, audio: np.ndarray) -> float:
        start = time.perf_counter()

        tensor = torch.from_numpy(audio)

        with torch.inference_mode():
            probability = float(
                self.model(
                    tensor,
                    self.config.sample_rate,
                ).item()
            )

        self.total_vad_ms += (
            time.perf_counter() - start
        ) * 1000

        self.processed_blocks += 1
        self.last_probability = probability

        return probability

    def _finish(
        self,
        reason: str,
    ) -> SpeechUtterance | None:

        if (
            self.speech_count
            < self.minimum_speech_blocks
        ):
            self.rejected_utterances += 1
            self._reset_segmentation()
            return None

        audio = np.concatenate(
            self.frames
        ).astype(np.float32)

        self.utterance_id += 1

        utterance = SpeechUtterance(
            utterance_id=self.utterance_id,
            audio=audio,
            sample_rate=self.config.sample_rate,
            started_at=self.started_at,
            completed_at=time.monotonic(),
            duration_seconds=(
                len(audio) / self.config.sample_rate
            ),
            speech_seconds=(
                self.speech_count * self.block_seconds
            ),
            mean_speech_probability=float(
                np.mean(self.probabilities)
            ),
            maximum_speech_probability=float(
                np.max(self.probabilities)
            ),
            peak_amplitude=float(
                np.max(np.abs(audio))
            ),
            rms_amplitude=float(
                np.sqrt(np.mean(audio ** 2))
            ),
            completion_reason=reason,
        )

        self._reset_segmentation()

        return utterance

    def _process_block(
        self,
        timestamp: float,
        audio: np.ndarray,
    ) -> SpeechUtterance | None:

        probability = self._probability(audio)

        if not self.active:

            self.pre_roll.append(
                (timestamp, audio, probability)
            )

            if probability >= self.config.start_threshold:
                self.confirmation_count += 1
            else:
                self.confirmation_count = 0

            if (
                self.confirmation_count
                >= self.confirmation_blocks
            ):
                self.active = True

                self.started_at = (
                    self.pre_roll[0][0]
                    - self.block_seconds
                )

                self.frames = [
                    entry[1]
                    for entry in self.pre_roll
                ]

                self.probabilities = [
                    entry[2]
                    for entry in self.pre_roll
                    if entry[2]
                    >= self.config.continuation_threshold
                ]

                self.speech_count = len(
                    self.probabilities
                )

                self.silence_count = 0

                self.pre_roll.clear()

            return None

        self.frames.append(audio)

        if (
            probability
            >= self.config.continuation_threshold
        ):
            self.speech_count += 1
            self.silence_count = 0
            self.probabilities.append(probability)
        else:
            self.silence_count += 1

        if len(self.frames) >= self.maximum_blocks:
            return self._finish("maximum_duration")

        if self.silence_count >= self.silence_blocks:
            return self._finish("end_of_speech")

        return None

    def listen(
        self,
        duration_seconds: float | None = None,
    ) -> Iterator[SpeechUtterance]:

        if self.running:
            raise RuntimeError(
                "Listener is already running."
            )

        self._reset_segmentation()

        while True:
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                break

        self.running = True
        started = time.monotonic()

        last_discontinuity = (
            self.dropped_blocks,
            self.stream_errors,
        )

        try:
            with sd.InputStream(
                samplerate=self.config.sample_rate,
                blocksize=self.config.block_size,
                channels=1,
                dtype="float32",
                device=self.config.device,
                callback=self._audio_callback,
            ):
                while self.running:

                    if duration_seconds is not None:
                        elapsed = (
                            time.monotonic() - started
                        )

                        if elapsed >= duration_seconds:
                            break

                    try:
                        timestamp, audio = (
                            self.audio_queue.get(
                                timeout=0.1
                            )
                        )
                    except queue.Empty:
                        continue

                    discontinuity = (
                        self.dropped_blocks,
                        self.stream_errors,
                    )

                    if discontinuity != last_discontinuity:
                        self._reset_segmentation()

                        while True:
                            try:
                                self.audio_queue.get_nowait()
                            except queue.Empty:
                                break

                        last_discontinuity = discontinuity
                        continue

                    utterance = self._process_block(
                        timestamp,
                        audio,
                    )

                    if utterance is not None:
                        yield utterance

        finally:
            self.running = False
            self._reset_segmentation()

    def stop(self):
        self.running = False

    def get_status(self) -> dict:
        mean_vad_ms = (
            self.total_vad_ms / self.processed_blocks
            if self.processed_blocks
            else 0.0
        )

        return {
            "running": self.running,
            "speech_active": self.active,
            "last_probability": self.last_probability,
            "processed_blocks": self.processed_blocks,
            "completed_utterances": self.utterance_id,
            "rejected_utterances":
                self.rejected_utterances,
            "dropped_blocks": self.dropped_blocks,
            "stream_errors": self.stream_errors,
            "queued_blocks": self.audio_queue.qsize(),
            "mean_vad_ms": mean_vad_ms,
        }
