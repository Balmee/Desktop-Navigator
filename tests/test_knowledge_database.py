
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
import time

from copy import deepcopy
from datetime import datetime
from pathlib import Path
from statistics import mean

from aura.knowledge.catalogue import (
    KnowledgeCatalogue,
    KnowledgeValidationError,
)

from aura.knowledge.database import (
    KnowledgeDatabase,
)

from aura.knowledge.synchroniser import (
    KnowledgeSynchroniser,
)


def make_catalogue():

    hero = {
        "id": 1,
        "class_name": "hero_test",
        "name": "Test Hero",
        "hero_type": "test",
        "items": {
            f"signature{slot}": f"ability_{slot}"
            for slot in range(1, 5)
        },
        "popular_items": {
            "timestamp": 1000,
            "early_game": [{
                "item_id": 20,
                "class_name": "upgrade_test",
                "pick_pct": 50.0,
                "winrate_pct": 52.0,
            }],
        },
    }

    items = [
        {
            "id": slot + 10,
            "class_name": f"ability_{slot}",
            "name": f"Ability {slot}",
            "type": "ability",
        }
        for slot in range(1, 5)
    ]

    items.extend([
        {
            "id": 20,
            "class_name": "upgrade_test",
            "name": "Test Upgrade",
            "type": "upgrade",
            "cost": 800,
            "shopable": True,
            "disabled": False,
            "item_tier": 1,
            "item_slot_type": "spirit",
            "description": "Increases spirit power.",
        },
        {
            "id": 21,
            "class_name": "upgrade_disabled",
            "name": "Disabled Upgrade",
            "type": "upgrade",
            "cost": 500,
            "shopable": True,
            "disabled": True,
            "item_tier": 1,
            "item_slot_type": "vitality",
        },
    ])

    ranks = [{
        "tier": 0,
        "name": "Test Rank",
    }]

    return KnowledgeCatalogue(
        [hero],
        items,
        ranks,
        metadata={
            "patch_verified": False,
            "test_dataset": True,
        },
    )


def run_synthetic_tests():

    print("\n========== DATABASE TESTS ==========\n")

    catalogue = make_catalogue()

    with tempfile.TemporaryDirectory() as directory:

        path = Path(directory) / "test.sqlite3"

        with KnowledgeDatabase(path) as database:

            summary = database.import_catalogue(
                catalogue
            )

            assert summary["heroes"] == 1
            assert summary["items"] == 6
            assert summary["hero_abilities"] == 4
            assert summary["popular_items"] == 1
            assert summary["shop_items"] == 1

            print("PASS: Catalogue import")

            assert database.get_hero(1) == (
                catalogue.get_hero(1)
            )

            assert database.get_hero(
                "TEST-HERO"
            )["id"] == 1

            assert database.get_hero(
                "hero_test"
            )["id"] == 1

            print("PASS: Hero identity resolution")

            assert database.get_item(
                "Test Upgrade"
            )["id"] == 20

            assert database.get_item(20) == (
                catalogue.get_item(20)
            )

            print("PASS: Item identity resolution")

            assert database.get_hero("missing") is None
            assert database.get_item("missing") is None

            print("PASS: Unknown identity handling")

            assert database.get_rank(0) == (
                catalogue.get_rank(0)
            )

            print("PASS: Rank retrieval")

            assert database.get_hero_abilities(1) == (
                catalogue.get_hero_abilities(1)
            )

            print("PASS: Ability relationship retrieval")

            assert database.get_popular_items(
                1,
                "early_game",
            ) == catalogue.get_popular_items(
                1,
                "early_game",
            )

            print("PASS: Popular item retrieval")

            assert database.get_hero_profile(1) == (
                catalogue.get_hero_profile(1)
            )

            print("PASS: Complete hero profile parity")

            assert len(
                database.search_shop_items(
                    maximum_cost=800
                )
            ) == 1

            assert not database.search_shop_items(
                maximum_cost=799
            )

            print("PASS: Affordability filtering")

            assert len(
                database.search_shop_items(
                    category="spirit",
                    tier=1,
                )
            ) == 1

            assert not database.search_shop_items(
                category="vitality"
            )

            print("PASS: Category and tier filtering")

            assert len(
                database.search_shop_items("spirit")
            ) == 1

            print("PASS: Description search")

            assert not database.search_shop_items(
                "' OR 1=1 --"
            )

            assert database.get_hero(
                "' OR 1=1 --"
            ) is None

            print("PASS: Parameterised query handling")

            assert database.verify_integrity()["passed"]

            print("PASS: Database integrity")

            try:

                with database.connection:

                    database.connection.execute(
                        """
                        INSERT INTO hero_abilities
                        VALUES (?, ?, ?)
                        """,
                        (999, 1, 11),
                    )

            except sqlite3.IntegrityError:

                print("PASS: Foreign key enforcement")

            else:

                raise AssertionError(
                    "Invalid foreign key accepted."
                )

            database.import_catalogue(catalogue)

            assert database.get_summary() == summary

            print("PASS: Repeat import without duplication")

            invalid_heroes = deepcopy(
                catalogue.heroes
            )

            invalid_heroes[0]["items"][
                "signature1"
            ] = "missing_ability"

            invalid = KnowledgeCatalogue(
                invalid_heroes,
                catalogue.items,
                catalogue.ranks,
            )

            try:

                database.import_catalogue(invalid)

            except KnowledgeValidationError:

                assert database.get_summary() == summary

                print("PASS: Invalid catalogue rejection")

            else:

                raise AssertionError(
                    "Invalid catalogue accepted."
                )

            # Deliberately trigger a database constraint
            # failure after the replacement transaction
            # has started.

            duplicate_heroes = deepcopy(
                catalogue.heroes
            )

            records = duplicate_heroes[0][
                "popular_items"
            ]["early_game"]

            records.append(deepcopy(records[0]))

            duplicate = KnowledgeCatalogue(
                duplicate_heroes,
                catalogue.items,
                catalogue.ranks,
            )

            try:

                database.import_catalogue(duplicate)

            except sqlite3.IntegrityError:

                assert database.get_summary() == summary

                assert database.get_hero_profile(1) == (
                    catalogue.get_hero_profile(1)
                )

                print("PASS: Transaction rollback")

            else:

                raise AssertionError(
                    "Duplicate relationship accepted."
                )

        with KnowledgeDatabase(path) as database:

            assert database.get_summary() == summary

            assert database.get_hero_profile(1) == (
                catalogue.get_hero_profile(1)
            )

            assert database.verify_integrity()["passed"]

            print("PASS: Persistent database reopening")

    print("\nAll 18 synthetic database tests passed.")


def benchmark(callback, iterations=1000):

    timings = []

    for _ in range(iterations):

        started = time.perf_counter()

        callback()

        timings.append(
            (time.perf_counter() - started) * 1000
        )

    ordered = sorted(timings)

    return {
        "iterations": iterations,
        "mean_ms": round(mean(timings), 6),
        "p95_ms": round(
            ordered[int((len(ordered) - 1) * 0.95)],
            6,
        ),
        "maximum_ms": round(max(timings), 6),
    }


def latest_snapshot():

    directory = Path(
        "data/knowledge/snapshots"
    )

    snapshots = sorted(
        directory.glob("*.json")
    )

    if not snapshots:

        raise FileNotFoundError(
            "No knowledge snapshots found."
        )

    return snapshots[-1]


def run_live_validation(
    snapshot_path,
    database_path,
):

    print("\n========== SQLITE MIGRATION ==========\n")

    print("Snapshot:", snapshot_path)
    print("Database:", database_path)

    started = time.perf_counter()

    catalogue = KnowledgeSynchroniser.load_snapshot(
        snapshot_path
    )

    snapshot_load_ms = (
        time.perf_counter() - started
    ) * 1000

    with KnowledgeDatabase(database_path) as database:

        started = time.perf_counter()

        counts = database.import_catalogue(
            catalogue
        )

        import_ms = (
            time.perf_counter() - started
        ) * 1000

        audit = catalogue.audit()

        assert counts["heroes"] == audit["hero_count"]
        assert counts["items"] == audit["item_count"]
        assert counts["ranks"] == audit["rank_count"]

        assert counts["abilities"] == (
            audit["ability_count"]
        )

        assert counts["shop_items"] == (
            audit["shop_item_count"]
        )

        assert counts["hero_abilities"] == (
            audit["resolved_abilities"]
        )

        assert counts["popular_items"] == (
            audit["resolved_popularity"]
        )

        print(json.dumps(counts, indent=4))

        print("\n========== DATA PARITY ==========\n")

        for hero in catalogue.heroes:

            assert database.get_hero(
                hero["id"]
            ) == hero

            assert database.get_hero_profile(
                hero["id"]
            ) == catalogue.get_hero_profile(
                hero["id"]
            ), f"Profile mismatch: {hero.get('name')}"

        print(
            f"PASS: All {len(catalogue.heroes)} "
            "hero records and profiles"
        )

        for item in catalogue.items:

            assert database.get_item(
                item["id"]
            ) == item

        print(
            f"PASS: All {len(catalogue.items)} "
            "item records"
        )

        for rank in catalogue.ranks:

            assert database.get_rank(
                rank["tier"]
            ) == rank

        print(
            f"PASS: All {len(catalogue.ranks)} "
            "rank records"
        )

        database_shop = database.search_shop_items(
            limit=len(catalogue.items)
        )

        assert {
            item["id"] for item in database_shop
        } == {
            item["id"] for item in catalogue.shop_items
        }

        print("PASS: Complete shop item parity")

        for cost in (800, 1600, 3200, 6400):

            actual = database.search_shop_items(
                maximum_cost=cost,
                limit=len(catalogue.items),
            )

            expected = catalogue.search_shop_items(
                maximum_cost=cost,
                limit=len(catalogue.items),
            )

            assert {
                item["id"] for item in actual
            } == {
                item["id"] for item in expected
            }

        print("PASS: Affordability query parity")

        integrity = database.verify_integrity()

        assert integrity["passed"]

        print("PASS: Integrity and foreign keys")

        print("\n========== PERFORMANCE ==========\n")

        hero_name = "Infernus"

        performance = {
            "catalogue_hero_lookup": benchmark(
                lambda: catalogue.get_hero(hero_name)
            ),
            "database_hero_lookup": benchmark(
                lambda: database.get_hero(hero_name)
            ),
            "catalogue_hero_profile": benchmark(
                lambda: catalogue.get_hero_profile(
                    hero_name
                ),
                iterations=100,
            ),
            "database_hero_profile": benchmark(
                lambda: database.get_hero_profile(
                    hero_name
                ),
                iterations=100,
            ),
            "database_popular_items": benchmark(
                lambda: database.get_popular_items(
                    hero_name,
                    "early_game",
                )
            ),
            "database_affordable_items": benchmark(
                lambda: database.search_shop_items(
                    maximum_cost=1600
                )
            ),
        }

        print(json.dumps(performance, indent=4))

    started = time.perf_counter()

    with KnowledgeDatabase(database_path) as reopened:

        reopen_ms = (
            time.perf_counter() - started
        ) * 1000

        assert reopened.get_summary() == counts

        assert reopened.get_hero_profile(
            "Infernus"
        ) == catalogue.get_hero_profile(
            "Infernus"
        )

        assert reopened.get_metadata()[
            "catalogue_metadata"
        ] == catalogue.metadata

        assert reopened.verify_integrity()["passed"]

    print("PASS: Database persistence")

    report = {
        "summary": {
            **counts,
            "snapshot_load_ms": round(
                snapshot_load_ms,
                4,
            ),
            "database_import_ms": round(
                import_ms,
                4,
            ),
            "database_reopen_ms": round(
                reopen_ms,
                4,
            ),
            "database_size_bytes": (
                Path(database_path).stat().st_size
            ),
            "snapshot_size_bytes": (
                Path(snapshot_path).stat().st_size
            ),
            "all_hero_profiles_verified": True,
            "all_items_verified": True,
            "all_ranks_verified": True,
            "shop_parity_passed": True,
            "integrity_passed": True,
            "persistence_passed": True,
            "passed": True,
        },
        "performance": performance,
        "integrity": integrity,
        "knowledge_metadata": catalogue.metadata,
        "snapshot_path": str(snapshot_path),
        "database_path": str(database_path),
    }

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    directory = (
        Path("data/validation/knowledge_database")
        / timestamp
    )

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = directory / "report.json"

    report_path.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("\n========== SUMMARY ==========\n")

    print(json.dumps(
        report["summary"],
        indent=4,
    ))

    print("\nReport:", report_path)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
    )

    parser.add_argument(
        "--snapshot",
        type=Path,
        default=None,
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

        snapshot_path = (
            args.snapshot or latest_snapshot()
        )

        run_live_validation(
            snapshot_path,
            args.database,
        )


if __name__ == "__main__":
    main()
