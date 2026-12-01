
from __future__ import annotations

import argparse
import json

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aura.knowledge.game_version import (
    GameVersion,
    GameVersionDetector,
)

from aura.knowledge.knowledge_assessment import (
    AssessmentConfig,
    BuildAssociation,
    CompatibilityStatus,
    FreshnessStatus,
    IntegrityStatus,
    KnowledgeAssessmentEngine,
    KnowledgeUsagePolicy,
)

from aura.knowledge.snapshot_comparator import (
    SnapshotComparator,
    content_hash,
)

from aura.knowledge.synchroniser import (
    KnowledgeSynchroniser,
)

from test_knowledge_database import make_catalogue

from test_snapshot_comparator import clone_catalogue


NOW = datetime(
    2026, 12, 1, 12, 0,
    tzinfo=timezone.utc,
)


def make_version(**overrides):

    values = {
        "detected": True,
        "installation_exists": True,
        "game_name": "Deadlock",
        "build_id": "12345678",
        "update_pending": False,
    }

    values.update(overrides)

    return GameVersion(**values)


def make_assessment_catalogue(
    snapshot_age=0,
    source_age=600,
):

    original = make_catalogue()

    created_at = NOW - timedelta(
        seconds=snapshot_age
    )

    metadata = {
        "created_at": created_at.isoformat(),
        "sources": {
            name: {
                "age_seconds": source_age,
            }
            for name in (
                "heroes",
                "items",
                "ranks",
            )
        },
    }

    return clone_catalogue(
        original,
        metadata=metadata,
    )


def catalogue_hash(catalogue):

    return content_hash(
        SnapshotComparator.catalogue_content(
            catalogue
        )
    )


def expect_error(callback):

    try:

        callback()

    except ValueError:

        return

    raise AssertionError(
        "Expected ValueError."
    )


def run_synthetic_tests():

    print(
        "\n========== KNOWLEDGE ASSESSMENT TESTS ==========\n"
    )

    engine = KnowledgeAssessmentEngine()

    catalogue = make_assessment_catalogue()

    version = make_version()

    expected_hash = catalogue_hash(catalogue)

    association = BuildAssociation(
        content_hash=expected_hash,
        build_id=version.build_id,
        provenance="synthetic_test_only",
        trusted=True,
    )

    def assess(
        data=catalogue,
        game=version,
        expected=expected_hash,
        mapping=association,
    ):

        return engine.assess(
            catalogue=data,
            game_version=game,
            expected_content_hash=expected,
            association=mapping,
            now=NOW,
        )

    # 1. Fresh source data

    result = assess()

    assert result.freshness == FreshnessStatus.FRESH

    print("PASS: Fresh knowledge detection")

    # 2. Aging source data

    result = assess(
        data=make_assessment_catalogue(
            source_age=36 * 3600,
        )
    )

    assert result.freshness == FreshnessStatus.AGING

    print("PASS: Aging knowledge detection")

    # 3. Stale source data

    result = assess(
        data=make_assessment_catalogue(
            source_age=96 * 3600,
        )
    )

    assert result.freshness == FreshnessStatus.STALE

    print("PASS: Stale knowledge detection")

    # 4. Snapshot elapsed time

    result = assess(
        data=make_assessment_catalogue(
            snapshot_age=3600,
            source_age=600,
        )
    )

    assert result.sources[0].current_age_seconds == 4200

    print("PASS: Source age accumulation")

    # 5. Fresh snapshot containing old cached data

    result = assess(
        data=make_assessment_catalogue(
            snapshot_age=0,
            source_age=100 * 3600,
        )
    )

    assert result.freshness == FreshnessStatus.STALE

    print("PASS: Cached data age preservation")

    # 6. Missing source metadata

    incomplete = clone_catalogue(
        catalogue,
        metadata={
            "created_at": NOW.isoformat(),
            "sources": {},
        },
    )

    result = assess(data=incomplete)

    assert result.freshness == FreshnessStatus.UNKNOWN

    print("PASS: Missing source metadata")

    # 7. Missing timestamp

    incomplete = clone_catalogue(
        catalogue,
        metadata={
            "sources": catalogue.metadata["sources"],
        },
    )

    assert assess(
        data=incomplete
    ).freshness == FreshnessStatus.UNKNOWN

    print("PASS: Missing snapshot timestamp")

    # 8. Future timestamp

    future = make_assessment_catalogue(
        snapshot_age=-3600,
    )

    assert assess(
        data=future
    ).freshness == FreshnessStatus.UNKNOWN

    print("PASS: Future timestamp rejection")

    # 9. Invalid ages

    for value in (
        -1,
        True,
        "600",
        float("nan"),
        float("inf"),
        None,
    ):

        assert engine.parse_age(value) is None

    print("PASS: Invalid source age rejection")

    # 10. Worst-source freshness

    mixed = clone_catalogue(catalogue)

    mixed.metadata["sources"]["items"][
        "age_seconds"
    ] = 100 * 3600

    assert assess(
        data=mixed
    ).freshness == FreshnessStatus.STALE

    print("PASS: Conservative source aggregation")

    # 11. Integrity verified

    assert assess().integrity == IntegrityStatus.VERIFIED

    print("PASS: Matching content hash")

    # 12. Missing expected hash

    assert assess(
        expected=None
    ).integrity == IntegrityStatus.UNVERIFIED

    print("PASS: Missing integrity reference")

    # 13. Incorrect hash

    result = assess(expected="0" * 64)

    assert result.integrity == IntegrityStatus.INVALID
    assert result.usage_policy == KnowledgeUsagePolicy.BLOCKED

    print("PASS: Content mismatch blocks knowledge")

    # 14. Matching trusted build association

    result = assess()

    assert result.compatibility == (
        CompatibilityStatus.VERIFIED
    )

    assert result.patch_verified

    print("PASS: Trusted matching build association")

    # 15. Missing association

    result = assess(mapping=None)

    assert result.compatibility == (
        CompatibilityStatus.UNVERIFIED
    )

    assert not result.patch_verified

    print("PASS: Missing build association")

    # 16. Untrusted association

    result = assess(
        mapping=replace(
            association,
            trusted=False,
        )
    )

    assert result.compatibility == (
        CompatibilityStatus.UNVERIFIED
    )

    print("PASS: Untrusted association rejection")

    # 17. Association belongs to different content

    result = assess(
        mapping=replace(
            association,
            content_hash="0" * 64,
        )
    )

    assert result.compatibility == (
        CompatibilityStatus.UNVERIFIED
    )

    print("PASS: Association content binding")

    # 18. Different installed build

    result = assess(
        game=make_version(
            build_id="87654321",
        )
    )

    assert result.compatibility == (
        CompatibilityStatus.INCOMPATIBLE
    )

    assert result.usage_policy == (
        KnowledgeUsagePolicy.RESTRICTED
    )

    print("PASS: Incompatible build detection")

    # 19. Pending update

    result = assess(
        game=make_version(
            update_pending=True,
        )
    )

    assert result.compatibility == (
        CompatibilityStatus.UPDATE_PENDING
    )

    assert not result.patch_verified

    print("PASS: Pending update restriction")

    # 20. Unknown game version

    result = assess(
        game=GameVersion(detected=False)
    )

    assert result.compatibility == (
        CompatibilityStatus.GAME_UNKNOWN
    )

    print("PASS: Unknown game version handling")

    # 21. Full usage policy

    result = assess()

    assert result.usage_policy == (
        KnowledgeUsagePolicy.FULL
    )

    assert result.exact_statistics_allowed

    print("PASS: Full knowledge policy")

    # 22. Qualified usage policy

    result = assess(mapping=None)

    assert result.usage_policy == (
        KnowledgeUsagePolicy.QUALIFIED
    )

    assert not result.exact_statistics_allowed

    print("PASS: Qualified knowledge policy")

    # 23. Restricted usage policy

    result = assess(
        data=make_assessment_catalogue(
            source_age=100 * 3600,
        )
    )

    assert result.usage_policy == (
        KnowledgeUsagePolicy.RESTRICTED
    )

    print("PASS: Restricted knowledge policy")

    # 24. Freshness and compatibility independence

    assert result.compatibility == (
        CompatibilityStatus.VERIFIED
    )

    assert result.freshness == FreshnessStatus.STALE

    print("PASS: Independent freshness and compatibility")

    # 25. Invalid configuration

    expect_error(
        lambda: AssessmentConfig(
            fresh_seconds=100,
            stale_seconds=50,
        )
    )

    expect_error(
        lambda: AssessmentConfig(
            fresh_seconds=float("nan"),
        )
    )

    print("PASS: Invalid configuration rejection")

    # 26. Invalid association

    expect_error(
        lambda: BuildAssociation(
            content_hash="invalid",
            build_id="123",
            provenance="test",
        )
    )

    print("PASS: Invalid association rejection")

    # 27. JSON serialisation

    encoded = json.dumps(
        assess().to_dict(),
        allow_nan=False,
    )

    assert json.loads(encoded)["patch_verified"]

    print("PASS: JSON serialisation")

    # 28. Original catalogue preservation

    assert catalogue_hash(catalogue) == expected_hash

    assert catalogue.metadata["sources"]["items"][
        "age_seconds"
    ] == 600

    print("PASS: Original catalogue preservation")

    print(
        "\nAll 28 synthetic assessment tests passed."
    )


def select_snapshot(explicit_path):

    if explicit_path is not None:

        return explicit_path

    snapshots = sorted(
        Path(
            "data/knowledge/snapshots"
        ).glob("*.json")
    )

    if not snapshots:

        raise FileNotFoundError(
            "No knowledge snapshots found."
        )

    return snapshots[-1]


def run_live_validation(args):

    print(
        "\n========== LIVE KNOWLEDGE ASSESSMENT ==========\n"
    )

    snapshot_path = select_snapshot(
        args.snapshot
    )

    catalogue = KnowledgeSynchroniser.load_snapshot(
        snapshot_path
    )

    game_version = GameVersionDetector(
        steam_root=args.steam_root
    ).detect()

    engine = KnowledgeAssessmentEngine()

    assessment = engine.assess(
        catalogue=catalogue,
        game_version=game_version,
        expected_content_hash=args.expected_hash,

        # No externally verified association exists yet.
        association=None,
    )

    result = assessment.to_dict()

    passed = (
        assessment.integrity != IntegrityStatus.INVALID
        and len(assessment.sources) == 3
        and not assessment.patch_verified
        and not assessment.exact_statistics_allowed
        and assessment.usage_policy
        != KnowledgeUsagePolicy.FULL
    )

    report = {
        "summary": {
            "snapshot": str(snapshot_path),
            "installed_build_id": (
                assessment.installed_build_id
            ),
            "integrity": assessment.integrity.value,
            "freshness": assessment.freshness.value,
            "compatibility": (
                assessment.compatibility.value
            ),
            "usage_policy": (
                assessment.usage_policy.value
            ),
            "patch_verified": assessment.patch_verified,
            "processing_ms": assessment.processing_ms,
            "network_required": False,
            "passed": passed,
        },
        "assessment": result,
        "game_version": game_version.to_dict(),
    }

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    directory = (
        Path("data/validation/knowledge_assessment")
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

    print(json.dumps(
        report,
        indent=4,
        ensure_ascii=False,
    ))

    print("\nReport:", report_path)

    if not passed:

        raise SystemExit(1)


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
        "--steam-root",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--expected-hash",
        type=str,
        default=None,
    )

    args = parser.parse_args()

    run_synthetic_tests()

    if args.live:

        run_live_validation(args)


if __name__ == "__main__":
    main()
