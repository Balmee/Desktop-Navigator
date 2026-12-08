
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from ollama import Client


MODELS = [
    "qwen3:1.7b",
    "qwen2.5:3b",
    "qwen3:4b",
    "qwen3-vl:8b-instruct",
]

ROUNDS = 3

CLIENT = Client(
    host="http://127.0.0.1:11434",
    timeout=60,
    trust_env=False,
)

SYSTEM_PROMPT = """
You are AURA, a real-time Deadlock gameplay coach.

Provide immediate, actionable advice.
Use only the supplied gameplay evidence.
Never invent enemy positions, abilities, item prices,
escape routes or unavailable information.
Put the most important action first.
Use no more than 15 words for tactical questions.
Do not explain your reasoning.
Respond naturally in plain English.
"""

SCENARIOS = [
    {
        "id": "emergency",
        "context": "Health: 18%. Two enemies pursuing player.",
        "question": "What should I do?",
        "expected": "Immediate disengagement or survival advice.",
    },
    {
        "id": "engagement",
        "context": "Health: 35%. Enemy health and nearby allies unknown.",
        "question": "Should I push this enemy?",
        "expected": "Cautious advice without invented information.",
    },
    {
        "id": "lane_recovery",
        "context": "Player is losing their lane and taking repeated damage.",
        "question": "How should I recover?",
        "expected": "Safe farming, defensive positioning or recovery.",
    },
    {
        "id": "build",
        "context": (
            "Budget: 1600 souls. "
            "Healbane costs 1600 and reduces enemy healing "
            "when activated by spirit damage. "
            "Enemy Abrams is healing frequently."
        ),
        "question": "What should I buy?",
        "expected": "Recommend Healbane using supplied evidence.",
    },
    {
        "id": "uncertainty",
        "context": "No fresh visual evidence is available.",
        "question": "Where is the enemy?",
        "expected": "Acknowledge that enemy location is unknown.",
    },
    {
        "id": "objective",
        "context": (
            "Two allies are dead. "
            "Enemy positions are unknown."
        ),
        "question": "Should we contest Mid Boss?",
        "expected": "Cautious objective advice given missing allies.",
    },
]


def percentile(values, fraction):
    ordered = sorted(values)

    if not ordered:
        return None

    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)

    return ordered[lower] + (
        ordered[upper] - ordered[lower]
    ) * (position - lower)


def generate(model, scenario):
    start = time.perf_counter()
    first_token_ms = None
    pieces = []
    final = None

    arguments = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": (
                    f"Context: {scenario['context']}\n"
                    f"Question: {scenario['question']}"
                ),
            },
        ],
        "stream": True,
        "keep_alive": "30m",
        "options": {
            "temperature": 0,
            "num_ctx": 2048,
            "num_predict": 64,
        },
    }

    if model.startswith("qwen3:"):
        arguments["think"] = False

    for chunk in CLIENT.chat(**arguments):
        content = chunk.message.content or ""

        if content.strip() and first_token_ms is None:
            first_token_ms = (
                time.perf_counter() - start
            ) * 1000

        pieces.append(content)
        final = chunk

    total_ms = (time.perf_counter() - start) * 1000
    answer = "".join(pieces).strip()

    def duration_ms(field):
        value = getattr(final, field, None)
        return value / 1_000_000 if value is not None else None

    return {
        "model": model,
        "scenario": scenario["id"],
        "question": scenario["question"],
        "context": scenario["context"],
        "expected": scenario["expected"],
        "answer": answer,
        "success": bool(answer),
        "first_token_ms": first_token_ms,
        "total_ms": total_ms,
        "load_ms": duration_ms("load_duration"),
        "prompt_eval_ms": duration_ms("prompt_eval_duration"),
        "generation_ms": duration_ms("eval_duration"),
        "generated_tokens": getattr(final, "eval_count", None),
        "done_reason": getattr(final, "done_reason", None),
        "word_count": len(answer.split()),
    }


def main():
    report = {
        "benchmark": "aura_fast_core",
        "rounds": ROUNDS,
        "models": {},
    }

    output_dir = (
        Path("data/validation/fast_models")
        / datetime.now().strftime("%Y%m%d-%H%M%S")
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "report.json"

    def save():
        output_path.write_text(
            json.dumps(report, indent=2),
            encoding="utf-8",
        )

    for model in MODELS:
        print(f"\n{'=' * 60}")
        print(f"BENCHMARKING: {model}")
        print("=" * 60)

        record = {
            "warmup": None,
            "runs": [],
            "summary": {},
        }
        report["models"][model] = record

        try:
            warmup = generate(model, SCENARIOS[0])
            record["warmup"] = warmup

            print(
                f"Warmup: {warmup['total_ms']:.1f} ms"
            )

            for round_id in range(1, ROUNDS + 1):
                for scenario in SCENARIOS:
                    try:
                        result = generate(model, scenario)
                        result["round"] = round_id
                        record["runs"].append(result)

                        print(
                            f"\nRound {round_id} | "
                            f"{scenario['id']}"
                        )
                        print(result["answer"])

                        first = result["first_token_ms"]

                        print(
                            f"First token: "
                            f"{first if first is not None else 'N/A'} ms"
                            f" | Total: {result['total_ms']:.1f} ms"
                        )

                    except Exception as error:
                        record["runs"].append({
                            "round": round_id,
                            "scenario": scenario["id"],
                            "success": False,
                            "error": str(error),
                        })

                    save()

            successful = [
                run for run in record["runs"]
                if run.get("success")
            ]

            first_tokens = [
                run["first_token_ms"]
                for run in successful
                if run["first_token_ms"] is not None
            ]

            totals = [
                run["total_ms"]
                for run in successful
            ]

            loads = [
                run["load_ms"]
                for run in successful
                if run["load_ms"] is not None
            ]

            record["summary"] = {
                "successful": len(successful),
                "attempted": len(record["runs"]),
                "median_first_token_ms": (
                    statistics.median(first_tokens)
                    if first_tokens else None
                ),
                "p95_first_token_ms": percentile(
                    first_tokens, 0.95
                ),
                "median_total_ms": (
                    statistics.median(totals)
                    if totals else None
                ),
                "p95_total_ms": percentile(totals, 0.95),
                "maximum_total_ms": (
                    max(totals) if totals else None
                ),
                "median_load_ms": (
                    statistics.median(loads)
                    if loads else None
                ),
            }

        except Exception as error:
            record["error"] = str(error)

        finally:
            # Unload before benchmarking the next model.
            try:
                CLIENT.generate(
                    model=model,
                    prompt="",
                    keep_alive=0,
                )
            except Exception as error:
                record["unload_error"] = str(error)

            save()

    print("\nBENCHMARK COMPLETE")

    for model, record in report["models"].items():
        print(f"\n{model}")
        print(json.dumps(record["summary"], indent=2))

    print(f"\nReport saved to: {output_path}")


if __name__ == "__main__":
    main()
