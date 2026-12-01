
from __future__ import annotations

import argparse
import json
import time

from datetime import datetime
from pathlib import Path
from statistics import mean

from PIL import Image

from aura.perception.deadlock_observer import (
    DeadlockObserver,
)

from aura.perception.vision_worker import (
    AsyncVisionWorker,
    VisionWorkerConfig,
)

from aura.perception.vision_types import (
    VisionResultStatus,
)

from aura.perception.ollama_vision_analyser import (
    OllamaVisionAnalyser,
    OllamaVisionConfig,
)

from aura.perception.compact_vision_analyser import (
    CompactVisionAnalyser,
)


OUTPUT_ROOT = Path(
    "data/validation/ollama_vision"
)


def capture_image(delay):

    observer = DeadlockObserver()

    print(
        f"\nSwitch to Deadlock within "
        f"{delay:.1f} seconds..."
    )

    time.sleep(delay)

    captured_at = time.monotonic()

    image = observer.capture_game_window()

    if image is None:

        raise RuntimeError(
            "Deadlock is not available for "
            "foreground observation."
        )

    return image, captured_at


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--image",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=5.0,
    )

    parser.add_argument(
        "--runs",
        type=int,
        default=3,
    )

    parser.add_argument(
        "--width",
        type=int,
        default=1280,
    )

    parser.add_argument(
        "--height",
        type=int,
        default=720,
    )

    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
    )

    parser.add_argument(
        "--num-predict",
        type=int,
        default=1536,
    )

    parser.add_argument(
        "--model",
        default="qwen3-vl:8b-instruct",
    )

    parser.add_argument(
        "--save-image",
        action="store_true",
    )

    parser.add_argument(
        "--compact",
        action="store_true",
    )

    parser.add_argument(
        "--temperature",
        type=float,
        default=0.1,
    )

    args = parser.parse_args()

    if args.runs < 1:

        parser.error(
            "Runs must be at least one."
        )

    if args.delay < 0:

        parser.error(
            "Delay cannot be negative."
        )

    session_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output = OUTPUT_ROOT / session_id

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    config = OllamaVisionConfig(
        model=args.model,
        timeout_seconds=args.timeout,
        maximum_image_width=args.width,
        maximum_image_height=args.height,
        num_predict=args.num_predict,
        temperature=args.temperature,
    )

    analyser_class = (
        CompactVisionAnalyser
        if args.compact
        else OllamaVisionAnalyser
    )

    analyser = analyser_class(config)

    # Diagnostic limits are intentionally generous.
    # This is a latency benchmark, not live coaching.

    worker = AsyncVisionWorker(
        analyser,
        VisionWorkerConfig(
            maximum_request_age_seconds=10.0,
            maximum_result_age_seconds=(
                args.timeout + 30.0
            ),
        ),
    )

    print(
        "\n========== OLLAMA VISION TEST ==========\n"
    )

    print(f"Session: {session_id}")
    print(f"Model: {args.model}")
    print(f"Runs: {args.runs}")

    print(
        f"Maximum input size: "
        f"{args.width} x {args.height}"
    )

    if args.image is not None:

        with Image.open(args.image) as source:

            image = source.convert("RGB")

        captured_at = time.monotonic()

        print(
            f"Source image: {args.image}"
        )

    else:

        image, captured_at = capture_image(
            args.delay
        )

    original_size = list(image.size)

    print(
        f"Original image size: {original_size}"
    )

    if args.save_image:

        image.save(
            output / "source.png"
        )

    results = []

    submission_times = []

    errors = []

    worker.start()

    try:

        for run in range(1, args.runs + 1):

            print(
                f"\n========== RUN {run} "
                f"/ {args.runs} ==========\n"
            )

            # Reuse the same image for controlled
            # cold/warm inference comparison.
            #
            # This timestamp is the start of an
            # offline benchmark trial, not a new
            # live gameplay capture.

            trial_timestamp = time.monotonic()

            start = time.perf_counter()

            request_id = worker.submit(
                image=image,
                frame_id=run,
                continuity_id=1,
                captured_at=trial_timestamp,
                reason="offline_vision_benchmark",
                context={
                    "benchmark": True,
                    "original_capture_monotonic": (
                        captured_at
                    ),
                },
            )

            submission_ms = (
                time.perf_counter() - start
            ) * 1000

            submission_times.append(
                submission_ms
            )

            print(
                f"Request submitted: {request_id}"
            )

            print(
                f"Submission latency: "
                f"{submission_ms:.3f} ms"
            )

            print(
                "Waiting for local vision inference..."
            )

            idle = worker.wait_until_idle(
                timeout=args.timeout + 10.0
            )

            if not idle:

                errors.append({
                    "run": run,
                    "error": "Worker wait timed out.",
                })

                print(
                    "ERROR: Worker wait timed out."
                )

                worker.invalidate()

                break

            completed = worker.poll_results()

            if len(completed) != 1:

                errors.append({
                    "run": run,
                    "error": (
                        "Expected exactly one result."
                    ),
                })

                print(
                    "ERROR: No usable result."
                )

                continue

            result = completed[0]

            assert result.request_id == request_id

            serialised = result.to_dict()

            results.append(serialised)

            result_path = (
                output / f"run_{run:02d}.json"
            )

            result_path.write_text(
                json.dumps(
                    serialised,
                    indent=4,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            if (
                result.status
                != VisionResultStatus.SUCCESS
            ):

                errors.append({
                    "run": run,
                    "error": result.error,
                })

                print(
                    f"ERROR: {result.error}"
                )

                continue

            analysis = result.analysis

            print(
                "\nVisual evidence:\n"
            )

            print(
                json.dumps(
                    analysis["evidence"],
                    indent=4,
                )
            )

            print(
                "\nPerformance:\n"
            )

            print(
                json.dumps(
                    analysis["performance"],
                    indent=4,
                )
            )

            print(
                f"\nWorker inference latency: "
                f"{result.inference_ms:.3f} ms"
            )

            print(
                f"Saved to: {result_path}"
            )

    finally:

        stopped = worker.stop(
            timeout=5.0
        )

    successful = [
        result
        for result in results
        if result["status"] == "success"
    ]

    inference_times = [
        result["inference_ms"]
        for result in successful
    ]

    summary = {
        "session_id": session_id,

        "model": args.model,

        "benchmark_type": (
            "repeated_static_image"
        ),

        "original_image_size": original_size,

        "requested_runs": args.runs,

        "successful_runs": len(successful),

        "failed_runs": len(errors),

        "mean_submission_ms": round(
            mean(submission_times),
            3,
        ) if submission_times else None,

        "mean_inference_ms": round(
            mean(inference_times),
            3,
        ) if inference_times else None,

        "first_run_inference_ms": (
            inference_times[0]
            if successful
            and successful[0]["frame_id"] == 1
            else None
        ),

        "mean_subsequent_run_ms": (
            round(
                mean([
                    result["inference_ms"]
                    for result in successful
                    if result["frame_id"] > 1
                ]),
                3,
            )
            if any(
                result["frame_id"] > 1
                for result in successful
            )
            else None
        ),

        "worker_stopped": stopped,

        "worker_statistics": (
            worker.get_status()["statistics"]
        ),

        "errors": errors,

        "passed": (
            len(successful) == args.runs
            and not errors
            and stopped
        ),
        "schema_version": analyser.schema_version,

        "configuration": {
            "width": args.width,
            "height": args.height,
            "num_predict": args.num_predict,
            "temperature": args.temperature,
        },
    }

    report_path = output / "report.json"

    report_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "results": results,
            },
            indent=4,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        "\n========== VISION SUMMARY ==========\n"
    )

    print(
        json.dumps(
            summary,
            indent=4,
        )
    )

    print(
        f"\nReport: {report_path.resolve()}"
    )

    if not summary["passed"]:

        raise SystemExit(1)


if __name__ == "__main__":

    main()
