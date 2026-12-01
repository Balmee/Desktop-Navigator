
from __future__ import annotations

import time

from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np

from faster_whisper import WhisperModel


@dataclass(frozen=True)
class SpeechTranscriptionConfig:
    model_path: str = "models/whisper/small.en"

    device: str = "cpu"
    compute_type: str = "int8"

    language: str = "en"

    beam_size: int = 1
    cpu_threads: int = 4

    maximum_audio_seconds: float = 31.0

    initial_prompt: str | None = None


@dataclass(frozen=True)
class TranscriptionSegment:
    start: float
    end: float
    text: str

    average_log_probability: float
    no_speech_probability: float


@dataclass(frozen=True)
class TranscriptionResult:
    success: bool
    text: str

    language: str | None
    audio_duration_seconds: float

    processing_ms: float
    real_time_factor: float | None

    segments: tuple[TranscriptionSegment, ...]

    model: str
    device: str
    compute_type: str

    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class SpeechTranscriber:

    SAMPLE_RATE = 16000

    def __init__(
        self,
        config: SpeechTranscriptionConfig | None = None,
    ):
        self.config = (
            config or SpeechTranscriptionConfig()
        )

        model_path = Path(
            self.config.model_path
        ).resolve()

        if not model_path.is_dir():
            raise FileNotFoundError(
                f"Local Whisper model not found: "
                f"{model_path}"
            )

        started = time.perf_counter()

        self.model = WhisperModel(
            str(model_path),
            device=self.config.device,
            compute_type=self.config.compute_type,
            cpu_threads=self.config.cpu_threads,
            local_files_only=True,
        )

        self.model_load_ms = (
            time.perf_counter() - started
        ) * 1000

    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
    ) -> TranscriptionResult:

        started = time.perf_counter()

        duration = 0.0

        try:
            if sample_rate != self.SAMPLE_RATE:
                raise ValueError(
                    "Expected 16 kHz audio."
                )

            if not isinstance(audio, np.ndarray):
                raise TypeError(
                    "Audio must be a NumPy array."
                )

            if audio.ndim != 1:
                raise ValueError(
                    "Expected mono audio."
                )

            if audio.size == 0:
                raise ValueError(
                    "Audio is empty."
                )

            audio = np.ascontiguousarray(
                audio,
                dtype=np.float32,
            )

            if not np.isfinite(audio).all():
                raise ValueError(
                    "Audio contains invalid samples."
                )

            if np.max(np.abs(audio)) > 1.0:
                raise ValueError(
                    "Audio exceeds normalised range."
                )

            duration = (
                len(audio) / self.SAMPLE_RATE
            )

            if duration > self.config.maximum_audio_seconds:
                raise ValueError(
                    "Audio exceeds maximum duration."
                )

            segments, info = self.model.transcribe(
                audio,
                language=self.config.language,
                beam_size=self.config.beam_size,
                temperature=0.0,
                vad_filter=False,
                condition_on_previous_text=False,
                initial_prompt=self.config.initial_prompt,
                word_timestamps=False,
            )

            # Faster-Whisper performs transcription
            # when its segment generator is consumed.
            collected = []

            for segment in segments:
                collected.append(
                    TranscriptionSegment(
                        start=float(segment.start),
                        end=float(segment.end),
                        text=segment.text.strip(),
                        average_log_probability=float(
                            segment.avg_logprob
                        ),
                        no_speech_probability=float(
                            segment.no_speech_prob
                        ),
                    )
                )

            text = " ".join(
                segment.text
                for segment in collected
                if segment.text
            ).strip()

            elapsed_ms = (
                time.perf_counter() - started
            ) * 1000

            return TranscriptionResult(
                success=bool(text),
                text=text,
                language=info.language,
                audio_duration_seconds=duration,
                processing_ms=elapsed_ms,
                real_time_factor=(
                    elapsed_ms / 1000 / duration
                ),
                segments=tuple(collected),
                model=self.config.model_path,
                device=self.config.device,
                compute_type=self.config.compute_type,
                error=None if text else "No speech transcribed",
            )

        except Exception as exc:
            return TranscriptionResult(
                success=False,
                text="",
                language=None,
                audio_duration_seconds=duration,
                processing_ms=(
                    time.perf_counter() - started
                ) * 1000,
                real_time_factor=None,
                segments=(),
                model=self.config.model_path,
                device=self.config.device,
                compute_type=self.config.compute_type,
                error=str(exc),
            )
