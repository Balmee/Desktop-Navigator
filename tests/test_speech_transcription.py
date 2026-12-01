
import argparse
import json
import re
import time

from datetime import datetime
from pathlib import Path

from aura.voice.speech_listener import (
    SpeechListener,
    SpeechListenerConfig,
)

from aura.voice.speech_transcription import (
    SpeechTranscriber,
    SpeechTranscriptionConfig,
)


TEST_PHRASES = [
    "What should I build on Infernus?",
    "How do I counter Abrams in lane?",
    "I've only got eight hundred souls to spend.",
    "I'm losing health quickly. Should I back off?",
    "What should I do next?",
    "I'm playing Infernus against Abrams, "
    "and he keeps healing through my damage. "
    "What should I buy if I have sixteen hundred souls?",
]


DOMAIN_PROMPT = (
    "A conversation about the video game Deadlock. "
    "Heroes include Infernus, Abrams, Seven, "
    "Haze, Wraith and Vindicta. "
    "Items include Healbane, Mystic Burst, "
    "Extended Magazine and Spirit Lifesteal. "
    "Gameplay terminology includes souls, "
    "laning, farming, cooldowns and objectives."
)


def normalise(text):
    return re.findall(
        r"\b[\w']+\b",
        text.casefold().replace("’", "'"),
    )


def word_error_rate(reference, hypothesis):
    ref = normalise(reference)
    hyp = normalise(hypothesis)

    previous = list(range(len(hyp) + 1))

    for i, ref_word in enumerate(ref, 1):
        current = [i]

        for j, hyp_word in enumerate(hyp, 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1]
                    + int(ref_word != hyp_word),
                )
            )

        previous = current

    return previous[-1] / max(1, len(ref))


def capture_utterance(listener, timeout):
    generator = listener.listen(
        duration_seconds=timeout
    )

    try:
        return next(generator, None)
    finally:
        # Close the microphone before running
        # synchronous transcription.
        generator.close()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--model",
        default="models/whisper/small.en",
    )

    parser.add_argument(
        "--device",
        choices=["cpu", "cuda"],
        default="cpu",
    )

    parser.add_argument(
        "--compute-type",
        default="int8",
    )

    parser.add_argument(
        "--microphone",
        type=int,
        default=1,
    )

    parser.add_argument(
        "--threads",
        type=int,
        default=4,
    )

    parser.add_argument(
        "--beam-size",
        type=int,
        default=1,
    )

    parser.add_argument(
        "--domain-prompt",
        action="store_true",
    )

    args = parser.parse_args()

    print("=" * 70)
    print("AURA — LOCAL SPEECH TRANSCRIPTION")
    print("=" * 70)

    listener = SpeechListener(
        SpeechListenerConfig(
            device=args.microphone,
            silence_ms=896,
        )
    )

    transcriber = SpeechTranscriber(
        SpeechTranscriptionConfig(
            model_path=args.model,
            device=args.device,
            compute_type=args.compute_type,
            cpu_threads=args.threads,
            beam_size=args.beam_size,
            initial_prompt=(
                DOMAIN_PROMPT
                if args.domain_prompt
                else None
            ),
        )
    )

    print(
        f"Model loaded in "
        f"{transcriber.model_load_ms:.2f} ms"
    )

    print("Inference device:", args.device)
    print("Compute type:", args.compute_type)
    print("Domain prompt:", args.domain_prompt)

    results = []

    for index, phrase in enumerate(
        TEST_PHRASES, 1
    ):
        print("\n" + "-" * 70)
        print(
            f"Test {index}/{len(TEST_PHRASES)}"
        )

        print("\nPlease say:")
        print(phrase)

        input(
            "\nPress Enter when ready..."
        )

        print("Listening...")

        utterance = capture_utterance(
            listener,
            timeout=30,
        )

        if utterance is None:
            print("No completed utterance detected.")

            results.append({
                "reference": phrase,
                "success": False,
                "error": "No utterance detected",
            })

            continue

        print("Transcribing...")

        result = transcriber.transcribe(
            utterance.audio,
            utterance.sample_rate,
        )

        wer = word_error_rate(
            phrase,
            result.text,
        )

        print("Reference:", phrase)
        print("Recognised:", result.text)

        print(
            f"Audio duration: "
            f"{result.audio_duration_seconds:.3f}s"
        )

        print(
            f"Transcription latency: "
            f"{result.processing_ms:.2f}ms"
        )

        print(
            f"Real-time factor: "
            f"{result.real_time_factor}"
        )

        print(f"Word error rate: {wer:.2%}")

        if result.error:
            print("Error:", result.error)

        results.append({
            "reference": phrase,
            "success": result.success,
            "word_error_rate": wer,
            "utterance": utterance.metadata(),
            "transcription": result.to_dict(),
        })

    completed = [
        entry for entry in results
        if entry.get("success")
    ]

    latencies = [
        entry["transcription"]["processing_ms"]
        for entry in completed
    ]

    error_rates = [
        entry["word_error_rate"]
        for entry in completed
    ]

    summary = {
        "total": len(results),
        "successful": len(completed),
        "failed": len(results) - len(completed),
        "model_load_ms": transcriber.model_load_ms,
        "mean_transcription_ms": (
            sum(latencies) / len(latencies)
            if latencies else None
        ),
        "maximum_transcription_ms": (
            max(latencies)
            if latencies else None
        ),
        "mean_utterance_word_error_rate": (
            sum(error_rates) / len(error_rates)
            if error_rates else None
        ),
        "listener": listener.get_status(),
    }

    report = {
        "configuration": vars(args),
        "summary": summary,
        "results": results,
    }

    output = (
        Path("data/validation/speech_transcription")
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
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 70)
    print("VALIDATION SUMMARY")

    print(
        json.dumps(summary, indent=2)
    )

    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
