
from __future__ import annotations

import argparse
import json

from copy import deepcopy
from datetime import datetime
from pathlib import Path

from aura.knowledge.catalogue import KnowledgeCatalogue

from aura.knowledge.snapshot_comparator import (
    SnapshotComparator,
    content_hash,
)

from aura.knowledge.synchroniser import (
    KnowledgeSynchroniser,
)

from test_knowledge_database import make_catalogue


def clone_catalogue(
    catalogue,
    heroes=None,
    items=None,
    ranks=None,
    metadata=None,
):

    return KnowledgeCatalogue(
        deepcopy(
            catalogue.heroes
            if heroes is None else heroes
        ),
        deepcopy(
            catalogue.items
            if items is None else items
        ),
        deepcopy(
            catalogue.ranks
            if ranks is None else ranks
        ),
        metadata=deepcopy(
            catalogue.metadata
            if metadata is None else metadata
        ),
    )


def run_synthetic_tests():

    print("\n========== SNAPSHOT COMPARISON TESTS ==========\n")

    comparator = SnapshotComparator()

    original = make_catalogue()

    original_hash = content_hash(
        comparator.catalogue_content(original)
    )

    # 1. Identical content

    report = comparator.compare(
        original,
        clone_catalogue(original),
    )

    assert report["summary"]["content_identical"]
    assert report["summary"]["changed_entities"] == 0

    print("PASS: Identical snapshot comparison")

    # 2. Dictionary ordering

    assert content_hash(
        {"a": 1, "b": 2}
    ) == content_hash(
        {"b": 2, "a": 1}
    )

    print("PASS: Canonical dictionary hashing")

    # 3. Record ordering

    reordered = clone_catalogue(
        original,
        items=list(reversed(original.items)),
    )

    assert comparator.compare(
        original,
        reordered,
    )["summary"]["content_identical"]

    print("PASS: Entity ordering independence")

    # 4. Metadata-only changes

    metadata = deepcopy(original.metadata)
    metadata["retrieved_at"] = "new_timestamp"

    updated = clone_catalogue(
        original,
        metadata=metadata,
    )

    report = comparator.compare(original, updated)

    assert report["summary"]["content_identical"]
    assert report["summary"]["metadata_changed"]

    print("PASS: Metadata separated from content")

    # 5. Added entity

    items = deepcopy(original.items)

    items.append({
        "id": 999,
        "class_name": "upgrade_new",
        "name": "New Upgrade",
        "type": "upgrade",
        "cost": 800,
        "shopable": True,
    })

    report = comparator.compare(
        original,
        clone_catalogue(original, items=items),
    )

    assert report["summary"]["added"] == 1

    print("PASS: Added entity detection")

    # 6. Removed entity

    items = [
        item
        for item in original.items
        if item["id"] != 21
    ]

    report = comparator.compare(
        original,
        clone_catalogue(original, items=items),
    )

    assert report["summary"]["removed"] == 1

    print("PASS: Removed entity detection")

    # 7. Renamed entity

    items = deepcopy(original.items)

    item = next(
        item for item in items
        if item["id"] == 20
    )

    item["name"] = "Renamed Upgrade"

    report = comparator.compare(
        original,
        clone_catalogue(original, items=items),
    )

    assert report["summary"]["modified"] == 1
    assert report["summary"]["added"] == 0
    assert report["summary"]["removed"] == 0

    print("PASS: Stable identity after rename")

    # 8. Economy change

    items = deepcopy(original.items)

    item = next(
        item for item in items
        if item["id"] == 20
    )

    item["cost"] = 1600

    report = comparator.compare(
        original,
        clone_catalogue(original, items=items),
    )

    field = report["changes"][0]["fields"][0]

    assert field["path"] == "/cost"
    assert field["category"] == "economy"
    assert field["previous_value"] == 800
    assert field["current_value"] == 1600

    print("PASS: Item cost change detection")

    # 9. Nested gameplay property

    changes = comparator.compare_fields(
        {"properties": {"Damage": 100}},
        {"properties": {"Damage": 120}},
    )

    assert len(changes) == 1
    assert changes[0].category == "gameplay"
    assert changes[0].path == "/properties/Damage"

    print("PASS: Nested gameplay change")

    # 10. Visual asset change

    changes = comparator.compare_fields(
        {"images": {"portrait": "old.png"}},
        {"images": {"portrait": "new.png"}},
    )

    assert changes[0].category == "visual"

    print("PASS: Visual reference change")

    # 11. Popularity change

    changes = comparator.compare_fields(
        {"popular_items": {"pick_pct": 40}},
        {"popular_items": {"pick_pct": 50}},
    )

    assert changes[0].category == "popularity"

    print("PASS: Popularity classification")

    # 12. Description change

    changes = comparator.compare_fields(
        {"description": "Old description"},
        {"description": "New description"},
    )

    assert changes[0].category == "descriptive"

    print("PASS: Descriptive classification")

    # 13. Added field with null value

    changes = comparator.compare_fields(
        {},
        {"value": None},
    )

    assert changes[0].operation == "added"

    print("PASS: Missing versus null distinction")

    # 14. Removed field

    changes = comparator.compare_fields(
        {"value": 100},
        {},
    )

    assert changes[0].operation == "removed"
    assert changes[0].previous_value == 100

    print("PASS: Removed field detection")

    # 15. List ordering

    changes = comparator.compare_fields(
        {"values": [1, 2]},
        {"values": [2, 1]},
    )

    assert len(changes) == 1

    print("PASS: Ordered list change detection")

    # 16. Type change

    changes = comparator.compare_fields(
        {"value": True},
        {"value": 1},
    )

    assert len(changes) == 1

    print("PASS: Value type change detection")

    # 17. JSON pointer escaping

    changes = comparator.compare_fields(
        {"a/b~c": 1},
        {"a/b~c": 2},
    )

    assert changes[0].path == "/a~1b~0c"

    print("PASS: JSON pointer escaping")

    # 18. Duplicate identity rejection

    try:

        comparator.index_records(
            [{"id": 1}, {"id": 1}],
            "id",
        )

    except ValueError:

        print("PASS: Duplicate identity rejection")

    else:

        raise AssertionError(
            "Duplicate identity accepted."
        )

    # 19. Invalid identity rejection

    try:

        comparator.index_records(
            [{"id": True}],
            "id",
        )

    except ValueError:

        print("PASS: Invalid identity rejection")

    else:

        raise AssertionError(
            "Invalid identity accepted."
        )

    # 20. Rank comparison

    ranks = deepcopy(original.ranks)

    ranks[0]["name"] = "Updated Rank"

    report = comparator.compare(
        original,
        clone_catalogue(original, ranks=ranks),
    )

    assert report["datasets"]["ranks"]["modified"] == 1

    print("PASS: Rank comparison")

    # 21. Input preservation

    assert content_hash(
        comparator.catalogue_content(original)
    ) == original_hash

    print("PASS: Original catalogue preservation")

    # 22. JSON serialisation

    json.dumps(report, allow_nan=False)

    print("PASS: JSON serialisation")

    # 23. Patch uncertainty

    assert not report["summary"]["patch_change_confirmed"]

    print("PASS: Patch uncertainty preserved")

    # 24. Count consistency

    for counts in report["datasets"].values():

        assert counts["previous_count"] == (
            counts["unchanged"]
            + counts["modified"]
            + counts["removed"]
        )

        assert counts["current_count"] == (
            counts["unchanged"]
            + counts["modified"]
            + counts["added"]
        )

    assert comparator.classify_field(
        "/metadata/sources/items/age_seconds"
    ) == "metadata"

    assert comparator.classify_field(
        "/metadata/sources/items/processing_ms"
    ) == "metadata"

    print("PASS: Metadata classification precedence")

    print("PASS: Entity count consistency")

    print("\nAll 24 synthetic comparison tests passed.")


def select_snapshots(args):

    snapshots = sorted(
        Path(
            "data/knowledge/snapshots"
        ).glob("*.json")
    )

    if args.previous is not None and args.current is not None:

        return args.previous, args.current

    if args.previous is not None or args.current is not None:

        raise ValueError(
            "Specify both --previous and --current."
        )

    if not snapshots:

        raise FileNotFoundError(
            "No knowledge snapshots found."
        )

    if args.simulate:

        return snapshots[-1], snapshots[-1]

    if len(snapshots) < 2:

        raise RuntimeError(
            "Two snapshots are required. "
            "Use --simulate for a controlled test."
        )

    return snapshots[-2], snapshots[-1]


def simulate_update(catalogue):

    heroes = deepcopy(catalogue.heroes)
    items = deepcopy(catalogue.items)

    hero = heroes[0]

    description = hero.get("description")

    if isinstance(description, dict):

        description["playstyle"] = (
            str(description.get("playstyle") or "")
            + " Synthetic validation change."
        )

    else:

        hero["description"] = (
            str(description or "")
            + " Synthetic validation change."
        )

    shop_ids = {
        item["id"]
        for item in catalogue.shop_items
    }

    item = next(
        item
        for item in items
        if item["id"] in shop_ids
        and type(item.get("cost")) in (int, float)
    )

    item["cost"] += 100

    return clone_catalogue(
        catalogue,
        heroes=heroes,
        items=items,
    )


def run_live_validation(args):

    previous_path, current_path = select_snapshots(args)

    print("\n========== SNAPSHOT COMPARISON ==========\n")

    print("Previous:", previous_path)
    print("Current:", current_path)

    previous = KnowledgeSynchroniser.load_snapshot(
        previous_path
    )

    current = KnowledgeSynchroniser.load_snapshot(
        current_path
    )

    comparator = SnapshotComparator()

    baseline = comparator.compare(
        previous,
        previous,
    )

    assert baseline["summary"]["content_identical"]
    assert baseline["summary"]["changed_entities"] == 0

    if args.simulate:

        current = simulate_update(previous)

    report = comparator.compare(previous, current)

    summary = report["summary"]

    if args.simulate:

        assert summary["modified"] == 2
        assert summary["added"] == 0
        assert summary["removed"] == 0
        assert summary["categories"]["economy"] == 1
        assert summary["categories"]["descriptive"] == 1

    for counts in report["datasets"].values():

        assert counts["previous_count"] == (
            counts["unchanged"]
            + counts["modified"]
            + counts["removed"]
        )

        assert counts["current_count"] == (
            counts["unchanged"]
            + counts["modified"]
            + counts["added"]
        )

    assert summary["content_identical"] == (
        summary["changed_entities"] == 0
    )

    summary["passed"] = True
    summary["baseline_passed"] = True
    summary["simulated"] = args.simulate

    report["previous_snapshot"] = str(previous_path)
    report["current_snapshot"] = str(current_path)

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    directory = (
        Path("data/validation/snapshot_comparison")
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
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\n========== SUMMARY ==========\n")

    print(json.dumps(summary, indent=4))

    print("\n========== DATASETS ==========\n")

    print(json.dumps(
        report["datasets"],
        indent=4,
    ))

    print("\n========== CHANGED ENTITIES ==========\n")

    for change in report["changes"][:20]:

        print(
            change["operation"].upper(),
            change["entity_type"],
            change["entity_name"],
            f"({len(change['fields'])} fields)",
        )

        for field in change["fields"][:5]:

            print(
                "  ",
                field["category"],
                field["path"],
            )

    print("\nReport:", report_path)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
    )

    parser.add_argument(
        "--simulate",
        action="store_true",
    )

    parser.add_argument(
        "--previous",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--current",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    run_synthetic_tests()

    if args.live:

        run_live_validation(args)


if __name__ == "__main__":
    main()
