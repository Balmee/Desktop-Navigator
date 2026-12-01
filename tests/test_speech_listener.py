
import argparse
import json
import time

from datetime import datetime
from pathlib import Path

from aura.voice.speech_listener import (
    SpeechListener,
    SpeechListenerConfig,
)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--duration",
        type=float,
        default=60.0,
    )

    parser.add_argument(
        "--device",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=0.5,
    )

    args = parser.parse_args()

    config = SpeechListenerConfig(
        device=args.device,
        start_threshold=args.threshold,
        continuation_threshold=min(
            0.35,
            args.threshold,
        ),
    )

    print("=" * 70)
    print("AURA — CONTINUOUS SPEECH DETECTION")
    print("=" * 70)

    print("Device:", args.device)
    print("Duration:", args.duration)
    print("Sample rate:", config.sample_rate)
    print("Start threshold:", config.start_threshold)

    print("\nLoading Silero VAD...")

    load_start = time.perf_counter()

    listener = SpeechListener(config)

    load_ms = (
        time.perf_counter() - load_start
    ) * 1000

    print(f"Model loaded in {load_ms:.2f} ms")

    utterances = []

    print("\nListening. Speak naturally.")
    print("Leave a short pause between sentences.")
    print("Press Ctrl+C to stop.\n")

    started = time.monotonic()

    try:
        for utterance in listener.listen(
            duration_seconds=args.duration
        ):
            metadata = utterance.metadata()

            utterances.append(metadata)

            print("-" * 60)

            print(
                f"Utterance #{utterance.utterance_id}"
            )

            print(
                "Audio duration: "
                f"{utterance.duration_seconds:.3f}s"
            )

            print(
                "Detected speech: "
                f"{utterance.speech_seconds:.3f}s"
            )

            print(
                "Mean speech probability: "
                f"{utterance.mean_speech_probability:.3f}"
            )

            print(
                "Maximum speech probability: "
                f"{utterance.maximum_speech_probability:.3f}"
            )

            print(
                "Peak amplitude: "
                f"{utterance.peak_amplitude:.5f}"
            )

            print(
                "RMS amplitude: "
                f"{utterance.rms_amplitude:.5f}"
            )

            print(
                "Completion reason:",
                utterance.completion_reason,
            )

    except KeyboardInterrupt:
        listener.stop()

    finally:
        listener.stop()

    elapsed = time.monotonic() - started

    report = {
        "duration_seconds": elapsed,
        "model_load_ms": load_ms,
        "device": args.device,
        "configuration": {
            "sample_rate": config.sample_rate,
            "block_size": config.block_size,
            "start_threshold":
                config.start_threshold,
            "continuation_threshold":
                config.continuation_threshold,
            "silence_ms": config.silence_ms,
        },
        "summary": listener.get_status(),
        "utterances": utterances,
    }

    output = (
        Path("data/validation/speech_listener")
        / datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = output / "report.json"

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 70)
    print("VALIDATION SUMMARY")
    print("=" * 70)

    print(
        json.dumps(
            report["summary"],
            indent=2,
        )
    )

    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
