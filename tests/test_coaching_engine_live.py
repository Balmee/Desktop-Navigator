
import json
import time
from pathlib import Path
from datetime import datetime

from ollama import Client

from aura.knowledge.retrieval import KnowledgeRetriever
from aura.knowledge.grounded_knowledge import (
    EntityGrounder,
    SemanticItemSearch,
)
from aura.knowledge.query_planner import QueryPlanner
from aura.knowledge.mechanics_ranker import MechanicsRanker
from aura.knowledge.query_executor import QueryExecutor
from aura.knowledge.reliable_reasoner import ReliableReasoner
from aura.knowledge.coaching_engine import CoachingEngine

from test_query_planner import LIVE_CASES


def create_engine():
    client = Client(
        host="http://127.0.0.1:11434",
        trust_env=False,
        follow_redirects=False,
        timeout=120,
    )

    retriever = KnowledgeRetriever(
        "data/knowledge/deadlock.sqlite3"
    )

    grounder = EntityGrounder(retriever)

    semantic_search = SemanticItemSearch(
        retriever,
        client,
    )

    ranker = MechanicsRanker(
        retriever,
        semantic_search,
    )

    planner = QueryPlanner(
        client=client,
        grounder=grounder,
    )

    executor = QueryExecutor(
        retriever,
        semantic_search=ranker,
    )

    reasoner = ReliableReasoner(client)

    return CoachingEngine(
        planner=planner,
        grounder=grounder,
        executor=executor,
        reasoner=reasoner,
    )


def run_case(name, callback):
    start = time.perf_counter()

    try:
        result = callback()
    except Exception as exc:
        result = {
            "success": False,
            "error": str(exc),
            "text": None,
        }

    elapsed_ms = (
        time.perf_counter() - start
    ) * 1000

    print("\n" + "=" * 70)
    print(f"Scenario: {name}")
    print(f"Success: {result.get('success')}")
    print(f"Latency: {elapsed_ms / 1000:.3f}s")
    print(f"Mode: {result.get('mode')}")
    print(f"AURA: {result.get('text')}")

    if not result.get("success"):
        print(f"Error: {result.get('error')}")

    return {
        "name": name,
        "elapsed_ms": elapsed_ms,
        "result": result,
    }


def main():
    print("Initialising AURA Coaching Engine...")
    engine = create_engine()

    results = []

    # Strategic consultations
    for case in LIVE_CASES:
        results.append(
            run_case(
                case["name"],
                lambda c=case: engine.ask(
                    c["question"],
                    context=c.get("context"),
                ),
            )
        )

    # Synthetic tactical observations
    tactical_cases = [
        ("critical_health", 0.15, -20.0),
        ("rapid_health_loss", 0.55, -25.0),
        ("low_health", 0.30, -5.0),
        ("recovering_health", 0.45, 15.0),
        ("stable_health", 0.95, 0.0),
    ]

    for name, health, change in tactical_cases:
        results.append(
            run_case(
                name,
                lambda h=health, c=change: engine.tactical(
                    health_fraction=h,
                    observed_at=time.monotonic(),
                    continuity_id=1,
                    current_continuity_id=1,
                    observation_available=True,
                    change_pp=c,
                ),
            )
        )

    # Negative tests: inference should not run
    negative_cases = [
        (
            "stale_observation",
            {
                "health_fraction": 0.20,
                "observed_at": time.monotonic() - 5,
                "continuity_id": 1,
                "current_continuity_id": 1,
                "observation_available": True,
            },
        ),
        (
            "continuity_mismatch",
            {
                "health_fraction": 0.20,
                "observed_at": time.monotonic(),
                "continuity_id": 1,
                "current_continuity_id": 2,
                "observation_available": True,
            },
        ),
        (
            "observation_unavailable",
            {
                "health_fraction": 0.20,
                "observed_at": time.monotonic(),
                "continuity_id": 1,
                "current_continuity_id": 1,
                "observation_available": False,
            },
        ),
    ]

    negative_results = []

    for name, arguments in negative_cases:
        entry = run_case(
            name,
            lambda a=arguments: engine.tactical(**a),
        )

        entry["expected_rejection"] = True
        entry["passed"] = (
            entry["result"].get("success") is False
            and entry["result"].get("text") is None
        )

        negative_results.append(entry)

    strategic = results[:len(LIVE_CASES)]
    tactical = results[len(LIVE_CASES):]

    def summarise(entries):
        successful = sum(
            e["result"].get("success") is True
            for e in entries
        )

        return {
            "total": len(entries),
            "successful": successful,
            "failed": len(entries) - successful,
            "mean_latency_ms": sum(
                e["elapsed_ms"] for e in entries
            ) / len(entries),
            "maximum_latency_ms": max(
                e["elapsed_ms"] for e in entries
            ),
        }

    report = {
        "summary": {
            "strategic": summarise(strategic),
            "tactical": summarise(tactical),
            "negative_tests_passed": sum(
                e["passed"] for e in negative_results
            ),
            "negative_tests_total": len(negative_results),
        },
        "strategic_results": strategic,
        "tactical_results": tactical,
        "negative_results": negative_results,
        "patch_verified": False,
    }

    output = (
        Path("data/validation/coaching_engine")
        / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )

    output.mkdir(parents=True, exist_ok=True)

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
    print(json.dumps(report["summary"], indent=2))
    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
