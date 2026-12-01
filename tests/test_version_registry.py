
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from aura.knowledge.game_version import (
    GameVersionDetector,
)

from aura.knowledge.version_registry import (
    KnowledgeVersionRegistry,
    VersionRegistryError,
    file_hash,
)


def select_snapshot(explicit=None):

    if explicit is not None:

        return Path(explicit)

    snapshots = sorted(
        Path(
            "data/knowledge/snapshots"
        ).glob("*.json")
    )

    if not snapshots:

        raise FileNotFoundError(
            "No existing knowledge snapshot found."
        )

    return snapshots[-1]


def expect_error(callback, error_type=Exception):

    try:

        callback()

    except error_type:

        return

    raise AssertionError(
        "Expected exception was not raised."
    )


def run_registry_tests(snapshot):

    print(
        "\n========== VERSION REGISTRY TESTS ==========\n"
    )

    original_hash = file_hash(snapshot)

    started = time.perf_counter()

    with tempfile.TemporaryDirectory() as directory:

        root = Path(directory)

        registry = KnowledgeVersionRegistry(
            root / "versions"
        )

        # 1. Empty registry

        assert registry.get_active_version() is None

        assert registry.get_previous_version() is None

        print("PASS: Empty registry initialisation")

        # 2. No active catalogue

        expect_error(
            registry.load_active_catalogue,
            VersionRegistryError,
        )

        print("PASS: Missing active catalogue handling")

        # 3. No previous version

        expect_error(
            registry.rollback,
            VersionRegistryError,
        )

        print("PASS: Missing rollback target handling")

        # 4. Register first release

        first = registry.register_snapshot(
            snapshot,
            observed_build_id="12345678",
        )

        first_id = first["version_id"]

        assert registry.verify_version(
            first_id
        )["passed"]

        print("PASS: Snapshot registration")

        # 5. Registration does not activate

        assert registry.get_active_version() is None

        print("PASS: Registration isolated from activation")

        # 6. Initial activation

        registry.activate(first_id)

        assert registry.get_active_version() == first_id

        print("PASS: Initial version activation")

        # 7. Active catalogue loading

        catalogue = registry.load_active_catalogue()

        assert len(catalogue.heroes) == (
            first["counts"]["heroes"]
        )

        assert len(catalogue.items) == (
            first["counts"]["items"]
        )

        print("PASS: Active catalogue retrieval")

        # 8. Idempotent activation

        history_count = len(
            registry.load_registry()["history"]
        )

        result = registry.activate(first_id)

        assert not result["changed"]

        assert len(
            registry.load_registry()["history"]
        ) == history_count

        print("PASS: Idempotent activation")

        # 9. Register another release

        second = registry.register_snapshot(
            snapshot,
            observed_build_id="12345679",
        )

        second_id = second["version_id"]

        assert second_id != first_id

        assert second["content_hash"] == (
            first["content_hash"]
        )

        print("PASS: Release and content identity separation")

        # 10. Activate second release

        registry.activate(second_id)

        assert registry.get_active_version() == second_id

        assert registry.get_previous_version() == first_id

        print("PASS: Previous version retention")

        # 11. First release remains valid

        assert registry.verify_version(
            first_id
        )["passed"]

        print("PASS: Previous release preservation")

        # 12. Rollback

        registry.rollback()

        assert registry.get_active_version() == first_id

        print("PASS: Previous version rollback")

        # 13. History records rollback

        history = registry.load_registry()["history"]

        assert history[-1]["operation"] == "rollback"

        assert history[-1]["from_version"] == second_id

        assert history[-1]["to_version"] == first_id

        print("PASS: Rollback history")

        # 14. Restart persistence

        reopened = KnowledgeVersionRegistry(
            registry.root
        )

        assert reopened.get_active_version() == first_id

        print("PASS: Registry restart persistence")

        # 15. Invalid version identifier

        expect_error(
            lambda: registry.activate("../outside"),
            VersionRegistryError,
        )

        print("PASS: Unsafe version identifier rejection")

        # 16. Missing snapshot

        expect_error(
            lambda: registry.register_snapshot(
                root / "missing.json"
            ),
            FileNotFoundError,
        )

        print("PASS: Missing snapshot rejection")

        # 17. Invalid candidate

        invalid = root / "invalid.json"

        invalid.write_text(
            "not valid JSON",
            encoding="utf-8",
        )

        release_count = len(
            registry.list_versions()
        )

        expect_error(
            lambda: registry.register_snapshot(
                invalid
            )
        )

        assert len(
            registry.list_versions()
        ) == release_count

        assert registry.get_active_version() == first_id

        print("PASS: Invalid candidate isolation")

        # 18. Failed candidate staging cleanup

        assert not list(
            registry.staging.iterdir()
        )

        print("PASS: Failed staging cleanup")

        # 19. Failed atomic activation

        before = registry.registry_path.read_bytes()

        with patch(
            "aura.knowledge.version_registry.os.replace",
            side_effect=OSError(
                "Simulated atomic replacement failure"
            ),
        ):

            expect_error(
                lambda: registry.activate(second_id),
                OSError,
            )

        assert registry.registry_path.read_bytes() == before

        assert registry.get_active_version() == first_id

        print("PASS: Failed activation preserves registry")

        # 20. Snapshot tampering

        second_snapshot = (
            registry.releases
            / second_id
            / "snapshot.json"
        )

        with second_snapshot.open("ab") as file:

            file.write(b"\n")

        assert not registry.verify_version(
            second_id
        )["passed"]

        print("PASS: Snapshot tampering detection")

        # 21. Invalid release activation

        expect_error(
            lambda: registry.activate(second_id),
            VersionRegistryError,
        )

        assert registry.get_active_version() == first_id

        print("PASS: Invalid release activation rejection")

        # 22. Invalid rollback target

        expect_error(
            registry.rollback,
            VersionRegistryError,
        )

        assert registry.get_active_version() == first_id

        print("PASS: Invalid rollback target rejection")

        # 23. Release listing

        versions = registry.list_versions()

        assert len(versions) == 2

        assert sum(
            version["valid"]
            for version in versions
        ) == 1

        print("PASS: Valid and invalid release listing")

        # 24. Recovery inspection

        interrupted = (
            registry.staging / "interrupted_candidate"
        )

        interrupted.mkdir()

        recovery = registry.inspect_recovery()

        assert recovery["active_validation"]["passed"]

        assert not recovery[
            "previous_validation"
        ]["passed"]

        assert "interrupted_candidate" in (
            recovery["staging_entries"]
        )

        assert not recovery[
            "automatic_recovery_performed"
        ]

        print("PASS: Interrupted update inspection")

        # 25. Patch uncertainty

        assert not first["patch_verified"]

        assert not second["patch_verified"]

        print("PASS: Patch uncertainty preservation")

        # 26. Original snapshot unchanged

        assert file_hash(snapshot) == original_hash

        print("PASS: Original snapshot preservation")

        # 27. JSON serialisation

        json.dumps(
            recovery,
            allow_nan=False,
        )

        print("PASS: JSON serialisation")

    elapsed = (
        time.perf_counter() - started
    ) * 1000

    print(
        "\nAll 27 registry tests passed."
    )

    print(
        f"Total test duration: {elapsed:.2f} ms"
    )


def run_live_validation(snapshot):

    print(
        "\n========== LIVE VERSION VALIDATION ==========\n"
    )

    original_hash = file_hash(snapshot)

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output = (
        Path("data/validation/version_registry")
        / timestamp
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Use a separate validation registry.
    # Production knowledge remains untouched.

    registry = KnowledgeVersionRegistry(
        output / "versions"
    )

    game = GameVersionDetector().detect()

    started = time.perf_counter()

    first = registry.register_snapshot(
        snapshot,
        observed_build_id=game.build_id,
    )

    registration_ms = (
        time.perf_counter() - started
    ) * 1000

    started = time.perf_counter()

    registry.activate(
        first["version_id"]
    )

    activation_ms = (
        time.perf_counter() - started
    ) * 1000

    second = registry.register_snapshot(
        snapshot,
        observed_build_id=game.build_id,
    )

    registry.activate(
        second["version_id"]
    )

    started = time.perf_counter()

    registry.rollback()

    rollback_ms = (
        time.perf_counter() - started
    ) * 1000

    reopened = KnowledgeVersionRegistry(
        registry.root
    )

    active = reopened.get_active_version()

    first_validation = reopened.verify_version(
        first["version_id"]
    )

    second_validation = reopened.verify_version(
        second["version_id"]
    )

    source_unchanged = (
        file_hash(snapshot) == original_hash
    )

    state = reopened.load_registry()

    passed = (
        active == first["version_id"]
        and first_validation["passed"]
        and second_validation["passed"]
        and source_unchanged
        and first["content_hash"]
        == second["content_hash"]
        and first["version_id"]
        != second["version_id"]
        and len(state["history"]) == 3
    )

    report = {
        "summary": {
            "registered_versions": 2,
            "active_version": active,
            "previous_version": (
                reopened.get_previous_version()
            ),
            "identical_content": (
                first["content_hash"]
                == second["content_hash"]
            ),
            "rollback_passed": (
                active == first["version_id"]
            ),
            "restart_persistence_passed": (
                active == first["version_id"]
            ),
            "original_snapshot_unchanged": (
                source_unchanged
            ),
            "registration_ms": round(
                registration_ms, 4
            ),
            "activation_ms": round(
                activation_ms, 4
            ),
            "rollback_ms": round(
                rollback_ms, 4
            ),
            "history_entries": len(
                state["history"]
            ),
            "installed_build_id": game.build_id,
            "patch_verified": False,
            "production_registry_modified": False,
            "release_type": "snapshot_only",
            "passed": passed,
        },
        "first_release": first,
        "second_release": second,
        "first_validation": first_validation,
        "second_validation": second_validation,
        "registry": state,
        "recovery": reopened.inspect_recovery(),
    }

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

    if not passed:

        raise SystemExit(1)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--snapshot",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--live",
        action="store_true",
    )

    args = parser.parse_args()

    snapshot = select_snapshot(
        args.snapshot
    )

    print("Source snapshot:", snapshot)

    run_registry_tests(snapshot)

    if args.live:

        run_live_validation(snapshot)


if __name__ == "__main__":
    main()
