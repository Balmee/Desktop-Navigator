
from __future__ import annotations

import argparse
import json
import tempfile
import time

from copy import deepcopy
from datetime import datetime
from pathlib import Path

from aura.knowledge.catalogue import (
    KnowledgeCatalogue,
    KnowledgeValidationError,
)

from aura.knowledge.deadlock_api import (
    DeadlockAPIClient,
)

from aura.knowledge.synchroniser import (
    KnowledgeSynchroniser,
)


def make_catalogue():

    heroes = [{
        "id": 1,
        "class_name": "hero_test",
        "name": "Test Hero",
        "items": {
            "signature1": "ability_test",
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
    }]

    items = [
        {
            "id": 10,
            "class_name": "ability_test",
            "name": "Test Ability",
            "type": "ability",
        },
        {
            "id": 20,
            "class_name": "upgrade_test",
            "name": "Test Upgrade",
            "type": "upgrade",
            "shopable": True,
            "disabled": False,
            "cost": 800,
            "description": "Increases spirit power.",
        },
        {
            "id": 30,
            "class_name": "upgrade_disabled",
            "name": "Disabled Upgrade",
            "type": "upgrade",
            "shopable": True,
            "disabled": True,
            "cost": 500,
        },
    ]

    ranks = [{
        "tier": 0,
        "name": "Test Rank",
    }]

    return KnowledgeCatalogue(
        heroes,
        items,
        ranks,
    )


def expect_rejection(
    callback,
    description,
):

    try:

        callback()

    except KnowledgeValidationError:

        print(f"PASS: {description}")
        return

    raise AssertionError(
        f"Expected rejection: {description}"
    )


def run_synthetic_tests():

    print("\n========== CATALOGUE TESTS ==========\n")

    catalogue = make_catalogue()

    assert catalogue.get_hero(1)["name"] == "Test Hero"
    assert catalogue.get_hero("test hero")["id"] == 1
    assert catalogue.get_hero("TEST-HERO")["id"] == 1
    assert catalogue.get_hero("hero_test")["id"] == 1

    print("PASS: Hero identity resolution")

    assert catalogue.get_item(20)["cost"] == 800
    assert catalogue.get_item("Test Upgrade")["id"] == 20
    assert catalogue.get_item("upgrade_test")["id"] == 20

    print("PASS: Item identity resolution")

    assert catalogue.get_hero("nonexistent") is None
    assert catalogue.get_item("nonexistent") is None

    print("PASS: Unknown identity handling")

    assert len(catalogue.abilities) == 1
    assert len(catalogue.shop_items) == 1
    assert catalogue.shop_items[0]["id"] == 20

    print("PASS: Ability and shop item separation")

    abilities = catalogue.get_hero_abilities(1)

    assert len(abilities) == 4
    assert abilities[0]["resolved"]
    assert abilities[0]["ability"]["id"] == 10

    print("PASS: Hero ability relationship resolution")

    assert not abilities[1]["resolved"]
    assert abilities[1]["ability"] is None

    print("PASS: Missing ability reference handling")

    popular = catalogue.get_popular_items(
        1,
        "early_game",
    )

    assert popular[0]["resolved"]
    assert popular[0]["name"] == "Test Upgrade"
    assert popular[0]["cost"] == 800
    assert popular[0]["pick_pct"] == 50.0

    print("PASS: Popular item relationship resolution")

    assert len(
        catalogue.search_shop_items(
            maximum_cost=800
        )
    ) == 1

    assert not catalogue.search_shop_items(
        maximum_cost=799
    )

    print("PASS: Item affordability filtering")

    assert len(
        catalogue.search_shop_items("spirit")
    ) == 1

    print("PASS: Item description search")

    profile = catalogue.get_hero_profile(1)

    assert profile["name"] == "Test Hero"
    assert len(profile["abilities"]) == 4

    print("PASS: Hero profile construction")

    hero = catalogue.get_hero(1)
    hero["name"] = "Modified"

    assert catalogue.get_hero(1)["name"] == "Test Hero"

    print("PASS: Lookup result isolation")

    expect_rejection(
        lambda: KnowledgeCatalogue(
            catalogue.heroes * 2,
            catalogue.items,
            catalogue.ranks,
        ),
        "Duplicate identity rejection",
    )

    ambiguous_items = deepcopy(catalogue.items)

    duplicate = deepcopy(ambiguous_items[1])
    duplicate["id"] = 99
    duplicate["class_name"] = "upgrade_duplicate"

    ambiguous_items.append(duplicate)

    ambiguous = KnowledgeCatalogue(
        catalogue.heroes,
        ambiguous_items,
        catalogue.ranks,
    )

    expect_rejection(
        lambda: ambiguous.get_item("Test Upgrade"),
        "Ambiguous name rejection",
    )

    invalid_heroes = deepcopy(catalogue.heroes)

    invalid_heroes[0]["popular_items"][
        "early_game"
    ][0]["winrate_pct"] = 120

    invalid = KnowledgeCatalogue(
        invalid_heroes,
        catalogue.items,
        catalogue.ranks,
    )

    expect_rejection(
        lambda: invalid.get_popular_items(
            1,
            "early_game",
        ),
        "Invalid percentage rejection",
    )

    contradictory_heroes = deepcopy(
        catalogue.heroes
    )

    contradictory_heroes[0]["popular_items"][
        "early_game"
    ][0]["class_name"] = "upgrade_disabled"

    contradictory = KnowledgeCatalogue(
        contradictory_heroes,
        catalogue.items,
        catalogue.ranks,
    )

    result = contradictory.get_popular_items(
        1,
        "early_game",
    )

    assert not result[0]["resolved"]

    print("PASS: Contradictory reference rejection")

    audit = catalogue.audit()

    assert audit["resolved_abilities"] == 1
    assert audit["ability_references"] == 4
    assert audit["ability_resolution_pct"] == 25.0
    assert audit["popularity_resolution_pct"] == 100.0

    print("PASS: Relationship audit")

    with tempfile.TemporaryDirectory() as directory:

        path = Path(directory) / "snapshot.json"

        datasets = {
            "heroes": catalogue.heroes,
            "items": catalogue.items,
            "ranks": catalogue.ranks,
        }

        snapshot = {
            "metadata": {
                "schema_version": (
                    KnowledgeCatalogue.SCHEMA_VERSION
                ),
                "content_hash": (
                    KnowledgeSynchroniser._content_hash(
                        datasets
                    )
                ),
            },
            "datasets": datasets,
        }

        KnowledgeSynchroniser._write_json(
            path,
            snapshot,
        )

        loaded = KnowledgeSynchroniser.load_snapshot(
            path
        )

        assert loaded.get_hero(1) == catalogue.get_hero(1)

        print("PASS: Snapshot persistence")

        snapshot["datasets"]["heroes"][0]["name"] = (
            "Tampered Hero"
        )

        KnowledgeSynchroniser._write_json(
            path,
            snapshot,
        )

        expect_rejection(
            lambda: KnowledgeSynchroniser.load_snapshot(
                path
            ),
            "Snapshot integrity verification",
        )

    print("\nAll 18 synthetic tests passed.")


def run_live_validation(
    refresh: bool,
    allow_stale: bool,
    hero_name: str,
):

    print("\n========== KNOWLEDGE SYNCHRONISATION ==========\n")

    started = time.perf_counter()

    with DeadlockAPIClient() as client:

        synchroniser = KnowledgeSynchroniser(
            client
        )

        catalogue, snapshot_path = (
            synchroniser.synchronise(
                offline=not refresh,
                force_refresh=refresh,
                allow_stale=allow_stale,
            )
        )

    synchronisation_ms = (
        time.perf_counter() - started
    ) * 1000

    audit = catalogue.audit()

    print(json.dumps(
        audit,
        indent=4,
        ensure_ascii=False,
    ))

    print("\n========== HERO KNOWLEDGE ==========\n")

    profile = catalogue.get_hero_profile(
        hero_name
    )

    description = profile.get("description") or {}

    print("Hero:", profile["name"])
    print("Hero type:", profile["hero_type"])
    print("Role:", description.get("role"))
    print("Playstyle:", description.get("playstyle"))

    print("\nSignature abilities:")

    for entry in profile["abilities"]:

        ability = entry["ability"]

        print(
            f"Slot {entry['slot']}:",
            ability.get("name")
            if ability else "UNRESOLVED",
        )

    print("\n========== BUILD KNOWLEDGE ==========\n")

    for phase, records in (
        profile["popular_items"].items()
    ):

        print(f"\n{phase.upper()}")

        for item in records[:5]:

            print(
                f"{item['name'] or item['class_name']} | "
                f"Cost: {item['cost']} | "
                f"Pick: {item['pick_pct']:.2f}% | "
                f"Win: {item['winrate_pct']:.2f}% | "
                f"Shop eligible: {item['shop_eligible']}"
            )

    print("\n========== SNAPSHOT VALIDATION ==========\n")

    started = time.perf_counter()

    loaded = KnowledgeSynchroniser.load_snapshot(
        snapshot_path
    )

    snapshot_load_ms = (
        time.perf_counter() - started
    ) * 1000

    assert loaded.audit() == audit

    assert loaded.get_hero_profile(
        hero_name
    ) == profile

    print("PASS: Snapshot reload")

    print("\n========== LOOKUP BENCHMARK ==========\n")

    iterations = 1000

    started = time.perf_counter()

    for _ in range(iterations):

        catalogue.get_hero(hero_name)

    lookup_ms = (
        time.perf_counter() - started
    ) * 1000 / iterations

    summary = {
        "heroes": audit["hero_count"],
        "items": audit["item_count"],
        "abilities": audit["ability_count"],
        "shop_items": audit["shop_item_count"],
        "ranks": audit["rank_count"],
        "ability_resolution_pct": (
            audit["ability_resolution_pct"]
        ),
        "popularity_resolution_pct": (
            audit["popularity_resolution_pct"]
        ),
        "unresolved_abilities": len(
            audit["unresolved_abilities"]
        ),
        "unresolved_popular_items": len(
            audit["unresolved_popular_items"]
        ),
        "non_shop_popularity": len(
            audit["non_shop_popularity"]
        ),
        "synchronisation_ms": round(
            synchronisation_ms,
            4,
        ),
        "snapshot_load_ms": round(
            snapshot_load_ms,
            4,
        ),
        "mean_hero_lookup_ms": round(
            lookup_ms,
            6,
        ),
        "snapshot_size_bytes": (
            snapshot_path.stat().st_size
        ),
        "snapshot_reload_passed": True,
        "patch_verified": False,
    }

    report = {
        "summary": summary,
        "metadata": catalogue.metadata,
        "audit": audit,
        "example_hero": profile,
        "snapshot_path": str(snapshot_path),
    }

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_directory = (
        Path("data/validation/knowledge_catalogue")
        / timestamp
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = output_directory / "report.json"

    report_path.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("\n========== COMBINED SUMMARY ==========\n")

    print(json.dumps(summary, indent=4))

    print(f"\nSnapshot: {snapshot_path}")
    print(f"Report: {report_path}")


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
    )

    parser.add_argument(
        "--refresh",
        action="store_true",
    )

    parser.add_argument(
        "--allow-stale",
        action="store_true",
    )

    parser.add_argument(
        "--hero",
        default="Infernus",
    )

    args = parser.parse_args()

    run_synthetic_tests()

    if args.live or args.refresh:

        run_live_validation(
            refresh=args.refresh,
            allow_stale=args.allow_stale,
            hero_name=args.hero,
        )


if __name__ == "__main__":
    main()
