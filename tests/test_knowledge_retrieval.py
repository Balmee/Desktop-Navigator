
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tempfile
import time

from datetime import datetime
from pathlib import Path
from statistics import mean

from aura.knowledge.database import (
    KnowledgeDatabase,
)

from aura.knowledge.retrieval import (
    KnowledgeRetriever,
)

from test_knowledge_database import (
    make_catalogue,
)


def file_hash(path):

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def expect_error(callback, error_type):

    try:

        callback()

    except error_type:

        return

    raise AssertionError(
        f"Expected {error_type.__name__}"
    )


def run_synthetic_tests():

    print(
        "\n========== KNOWLEDGE RETRIEVAL TESTS ==========\n"
    )

    passed = []

    def record(name):

        passed.append(name)

        print(f"PASS: {name}")

    with tempfile.TemporaryDirectory() as directory:

        path = (
            Path(directory)
            / "knowledge.sqlite3"
        )

        catalogue = make_catalogue()

        with KnowledgeDatabase(path) as database:

            database.import_catalogue(catalogue)

        original_hash = file_hash(path)

        retriever = KnowledgeRetriever(path)

        # 1. Exact hero ID

        result = retriever.resolve_hero(1)

        assert result.found

        assert result.evidence[0].entity_id == 1

        record("Exact hero ID")

        # 2. Exact hero name

        result = retriever.resolve_hero(
            "Test Hero"
        )

        assert result.evidence[0].match_type == (
            "exact_name"
        )

        record("Exact hero name")

        # 3. Case and punctuation

        result = retriever.resolve_hero(
            "TEST-HERO"
        )

        assert result.evidence[0].entity_id == 1

        record("Normalised hero name")

        # 4. Class name

        assert retriever.resolve_hero(
            "hero_test"
        ).found

        record("Hero class name")

        # 5. Fuzzy hero matching

        result = retriever.resolve_hero(
            "Test Hreo"
        )

        assert result.found

        assert result.evidence[0].match_type == (
            "fuzzy_name"
        )

        record("Fuzzy hero matching")

        # 6. Unknown hero

        assert not retriever.resolve_hero(
            "zzzzzzzz"
        ).found

        record("Unknown hero handling")

        # 7. Empty query

        assert not retriever.resolve_hero(
            ""
        ).found

        record("Empty query handling")

        # 8. Exact item lookup

        result = retriever.resolve_item(
            "Test Upgrade"
        )

        assert result.evidence[0].entity_id == 20

        record("Exact item lookup")

        # 9. Disabled item exclusion

        assert not retriever.resolve_item(
            21
        ).found

        record("Disabled item exclusion")

        # 10. Non-shop item retrieval

        assert retriever.resolve_item(
            21,
            shop_only=False,
        ).found

        record("Explicit non-shop lookup")

        # 11. Ability relationships

        result = retriever.get_abilities(
            "Test Hero"
        )

        assert len(result.evidence) == 4

        record("Hero ability retrieval")

        # 12. Ability ordering

        assert [
            item.data["slot"]
            for item in result.evidence
        ] == [1, 2, 3, 4]

        record("Ability slot ordering")

        # 13. Fuzzy identity cannot silently
        # become a confirmed hero.

        expect_error(
            lambda: retriever.get_abilities(
                "Test Hreo"
            ),
            ValueError,
        )

        record("Unconfirmed hero rejection")

        # 14. Item description search

        result = retriever.search_items(
            "spirit power"
        )

        assert result.found

        assert result.evidence[0].entity_id == 20

        record("Item description search")

        # 15. Budget filtering

        assert retriever.search_items(
            maximum_cost=800
        ).found

        assert not retriever.search_items(
            maximum_cost=799
        ).found

        record("Item budget filtering")

        # 16. Category filtering

        assert retriever.search_items(
            category="spirit"
        ).found

        assert not retriever.search_items(
            category="vitality"
        ).found

        record("Item category filtering")

        # 17. Tier filtering

        assert retriever.search_items(
            tier=1
        ).found

        assert not retriever.search_items(
            tier=2
        ).found

        record("Item tier filtering")

        # 18. Popular item relationships

        result = retriever.get_popular_items(
            "Test Hero",
            "early_game",
        )

        assert len(result.evidence) == 1

        assert result.evidence[0].entity_id == 20

        record("Popular item retrieval")

        # 19. Popularity budget filtering

        assert not retriever.get_popular_items(
            1,
            "early_game",
            maximum_cost=799,
        ).found

        record("Popular item budget filtering")

        # 20. Empty build phase

        assert not retriever.get_popular_items(
            1,
            "late_game",
        ).found

        record("Empty build phase handling")

        # 21. Invalid build phase

        expect_error(
            lambda: retriever.get_popular_items(
                1,
                "invalid",
            ),
            ValueError,
        )

        record("Invalid build phase rejection")

        # 22. Hero context

        context = retriever.get_hero_context(1)

        assert context["hero"]["found"]

        assert len(
            context["abilities"]["evidence"]
        ) == 4

        assert len(
            context["popular_items"]
        ) == 3

        record("Complete hero context")

        # 23. Matchup context

        matchup = retriever.get_matchup_context(
            1,
            1,
        )

        assert matchup["player"]["hero"]["found"]

        assert matchup["opponent"]["hero"]["found"]

        record("Matchup context assembly")

        # 24. Patch uncertainty

        assert not context["patch_verified"]

        assert not result.evidence[0].patch_verified

        record("Patch uncertainty preservation")

        # 25. Evidence identifiers

        assert retriever.resolve_hero(
            1
        ).evidence[0].evidence_id == "hero:1"

        record("Stable evidence identifiers")

        # 26. SQL injection input

        result = retriever.search_items(
            "'; DROP TABLE items; --"
        )

        assert not result.found

        assert retriever.resolve_item(20).found

        record("SQL injection input isolation")

        # 27. Read-only enforcement

        with retriever._connect() as connection:

            expect_error(
                lambda: connection.execute(
                    "DELETE FROM heroes"
                ),
                sqlite3.OperationalError,
            )

        record("Read-only database enforcement")

        # 28. Invalid retrieval parameters

        expect_error(
            lambda: retriever.search_items(
                limit=0
            ),
            ValueError,
        )

        expect_error(
            lambda: retriever.search_items(
                maximum_cost=-1
            ),
            ValueError,
        )

        expect_error(
            lambda: retriever.search_items(
                maximum_cost=float("nan")
            ),
            ValueError,
        )

        record("Invalid parameters rejected")

        # 29. JSON serialisation

        json.dumps(
            context,
            allow_nan=False,
        )

        record("JSON serialisation")

        # 30. Source database preservation

        assert file_hash(path) == original_hash

        record("Source database unchanged")

    print(
        f"\nAll {len(passed)} retrieval tests passed."
    )


def run_live_validation(database_path):

    print(
        "\n========== LIVE KNOWLEDGE RETRIEVAL ==========\n"
    )

    retriever = KnowledgeRetriever(
        database_path
    )

    original_hash = file_hash(database_path)

    operations = {
        "infernus": lambda: (
            retriever.resolve_hero(
                "Infernus"
            ).to_dict()
        ),
        "abrams": lambda: (
            retriever.resolve_hero(
                "Abrams"
            ).to_dict()
        ),
        "fuzzy_infernus": lambda: (
            retriever.resolve_hero(
                "Inferuns"
            ).to_dict()
        ),
        "infernus_abilities": lambda: (
            retriever.get_abilities(
                "Infernus"
            ).to_dict()
        ),
        "extended_magazine": lambda: (
            retriever.resolve_item(
                "Extended Magazine"
            ).to_dict()
        ),
        "healing_reduction": lambda: (
            retriever.search_items(
                "healing reduction",
                limit=10,
            ).to_dict()
        ),
        "budget_items": lambda: (
            retriever.search_items(
                maximum_cost=1600,
                limit=10,
            ).to_dict()
        ),
        "early_game_build": lambda: (
            retriever.get_popular_items(
                "Infernus",
                "early_game",
                limit=10,
            ).to_dict()
        ),
        "hero_context": lambda: (
            retriever.get_hero_context(
                "Infernus"
            )
        ),
        "matchup_context": lambda: (
            retriever.get_matchup_context(
                "Infernus",
                "Abrams",
            )
        ),
    }

    results = {}

    timings = {}

    for name, operation in operations.items():

        samples = []

        result = None

        for _ in range(10):

            started = time.perf_counter()

            result = operation()

            samples.append(
                (
                    time.perf_counter()
                    - started
                ) * 1000
            )

        results[name] = result

        timings[name] = {
            "mean_ms": round(
                mean(samples), 4
            ),
            "maximum_ms": round(
                max(samples), 4
            ),
        }

        print(
            f"{name}: "
            f"{mean(samples):.3f} ms"
        )

        if "evidence" in result:

            for item in result["evidence"]:

                print(
                    "  -",
                    item["name"],
                    f"({item['relevance']:.2f})",
                )

    unchanged = (
        file_hash(database_path)
        == original_hash
    )

    checks = {
        "infernus_found": (
            results["infernus"]["found"]
        ),
        "abrams_found": (
            results["abrams"]["found"]
        ),
        "fuzzy_match_found": (
            results["fuzzy_infernus"]["found"]
        ),
        "abilities_found": (
            len(
                results["infernus_abilities"][
                    "evidence"
                ]
            ) == 4
        ),
        "extended_magazine_found": (
            results["extended_magazine"]["found"]
        ),
        "budget_items_found": (
            results["budget_items"]["found"]
        ),
        "budget_respected": all(
            item["data"]["cost"] <= 1600
            for item in results["budget_items"][
                "evidence"
            ]
        ),
        "popular_items_found": (
            results["early_game_build"]["found"]
        ),
        "matchup_context_found": (
            results["matchup_context"][
                "player"
            ]["hero"]["found"]
            and results["matchup_context"][
                "opponent"
            ]["hero"]["found"]
        ),
        "database_unchanged": unchanged,
    }

    report = {
        "summary": {
            "passed": all(checks.values()),
            "operations": len(operations),
            "benchmark_iterations": 10,
            "database_path": str(database_path),
            "database_unchanged": unchanged,
            "patch_verified": False,
            "network_required": False,
        },
        "checks": checks,
        "timings": timings,
        "results": results,
    }

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output = (
        Path("data/validation/knowledge_retrieval")
        / timestamp
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = output / "report.json"

    report_path.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            report["summary"],
            indent=4,
        )
    )

    print("\nReport:", report_path)

    if not report["summary"]["passed"]:

        raise SystemExit(1)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
    )

    parser.add_argument(
        "--database",
        type=Path,
        default=Path(
            "data/knowledge/deadlock.sqlite3"
        ),
    )

    args = parser.parse_args()

    run_synthetic_tests()

    if args.live:

        run_live_validation(
            args.database
        )


if __name__ == "__main__":

    main()
