
from __future__ import annotations

import argparse
import json
import tempfile
import time

from datetime import datetime
from pathlib import Path

import vdf

from aura.knowledge.game_version import (
    DEADLOCK_APP_ID,
    MANIFEST_FILENAME,
    GameVersionDetector,
    parse_timestamp,
)


def write_vdf(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        vdf.dumps(data),
        encoding="utf-8",
    )


def create_installation(
    library,
    build_id="12345678",
    **overrides,
):

    library = Path(library)

    installation = (
        library
        / "steamapps"
        / "common"
        / "Deadlock"
    )

    installation.mkdir(
        parents=True,
        exist_ok=True,
    )

    state = {
        "appid": DEADLOCK_APP_ID,
        "name": "Deadlock",
        "installdir": "Deadlock",
        "buildid": build_id,
        "LastUpdated": "1700000000",
        "StateFlags": "4",
        "BytesToDownload": "0",
        "BytesDownloaded": "0",
    }

    state.update(overrides)

    manifest = (
        library
        / "steamapps"
        / MANIFEST_FILENAME
    )

    write_vdf(
        manifest,
        {"AppState": state},
    )

    return manifest


def expect_error(callback):

    try:

        callback()

    except ValueError:

        return

    raise AssertionError(
        "Expected ValueError."
    )


def run_synthetic_tests():

    print("\n========== GAME VERSION TESTS ==========\n")

    with tempfile.TemporaryDirectory() as directory:

        root = Path(directory)

        steam = root / "Steam"

        manifest = create_installation(steam)

        detector = GameVersionDetector(steam)

        version = detector.detect()

        assert version.detected
        assert version.build_id == "12345678"
        assert version.installation_exists

        print("PASS: Primary Steam installation")

        assert version.app_id == DEADLOCK_APP_ID
        assert version.game_name == "Deadlock"

        print("PASS: Application identity")

        assert version.last_updated == (
            "2023-11-14T22:13:20+00:00"
        )

        print("PASS: UTC timestamp conversion")

        assert parse_timestamp("invalid") is None
        assert parse_timestamp("-1") is None
        assert parse_timestamp("0") is None

        print("PASS: Invalid timestamp handling")

        assert version.update_pending is None

        print("PASS: Unknown update state preserved")

        create_installation(
            steam,
            TargetBuildID="12345679",
        )

        assert detector.detect().update_pending is True

        print("PASS: Target build update detection")

        create_installation(
            steam,
            TargetBuildID="12345678",
        )

        assert detector.detect().update_pending is False

        print("PASS: Matching target build")

        create_installation(
            steam,
            BytesToDownload="1000",
            BytesDownloaded="200",
        )

        assert detector.detect().update_pending is True

        print("PASS: Incomplete download detection")

        create_installation(
            steam,
            appid="999999",
        )

        expect_error(
            lambda: detector.read_manifest(manifest)
        )

        print("PASS: Incorrect application rejection")

        create_installation(
            steam,
            build_id="invalid",
        )

        expect_error(
            lambda: detector.read_manifest(manifest)
        )

        print("PASS: Invalid build ID rejection")

        create_installation(
            steam,
            installdir="../outside",
        )

        expect_error(
            lambda: detector.read_manifest(manifest)
        )

        print("PASS: Unsafe installation path rejection")

        create_installation(
            steam,
            installdir="MissingDirectory",
        )

        missing = detector.detect()

        assert missing.detected
        assert not missing.installation_exists

        print("PASS: Missing installation directory")

        manifest.unlink()

        assert not detector.detect().detected

        print("PASS: Missing manifest handling")

        secondary = root / "GamesSSD"

        secondary_manifest = create_installation(
            secondary,
            build_id="98765432",
        )

        libraries = (
            steam
            / "steamapps"
            / "libraryfolders.vdf"
        )

        write_vdf(
            libraries,
            {
                "libraryfolders": {
                    "0": {
                        "path": str(steam),
                    },
                    "1": {
                        "path": str(secondary),
                    },
                }
            },
        )

        version = detector.detect()

        assert version.detected
        assert version.build_id == "98765432"

        print("PASS: Secondary Steam library")

        write_vdf(
            libraries,
            {
                "LibraryFolders": {
                    "1": str(secondary),
                }
            },
        )

        assert detector.detect().detected

        print("PASS: Legacy library format")

        create_installation(steam)

        version = detector.detect()

        assert not version.detected
        assert "Multiple" in version.reason

        print("PASS: Multiple installation ambiguity")

        selected = detector.read_manifest(
            secondary_manifest
        )

        assert selected.build_id == "98765432"

        print("PASS: Explicit manifest selection")

        invalid_root = root / "NonexistentSteam"

        assert not GameVersionDetector(
            invalid_root
        ).detect().detected

        print("PASS: Missing Steam installation")

        encoded = json.dumps(
            selected.to_dict(),
            allow_nan=False,
        )

        assert json.loads(encoded)["detected"]

        print("PASS: JSON serialisation")

        oversized = root / "oversized.acf"

        oversized.write_bytes(
            b"x" * (
                detector.MAXIMUM_MANIFEST_BYTES + 1
            )
        )

        expect_error(
            lambda: detector.read_manifest(oversized)
        )

        print("PASS: Oversized manifest rejection")

    print("\nAll 20 synthetic version tests passed.")


def run_live_validation(args):

    print("\n========== LOCAL GAME VERSION ==========\n")

    detector = GameVersionDetector(
        steam_root=args.steam_root
    )

    started = time.perf_counter()

    if args.manifest is not None:

        version = detector.read_manifest(
            args.manifest,
            steam_root=args.steam_root,
        )

    else:

        version = detector.detect()

    processing_ms = (
        time.perf_counter() - started
    ) * 1000

    passed = (
        version.detected
        and version.installation_exists
        and version.build_id is not None
    )

    report = {
        "summary": {
            "detected": version.detected,
            "installation_exists": (
                version.installation_exists
            ),
            "build_id": version.build_id,
            "update_pending": version.update_pending,
            "processing_ms": round(
                processing_ms,
                4,
            ),
            "network_required": False,
            "patch_verified": False,
            "passed": passed,
        },
        "game_version": version.to_dict(),
    }

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    directory = (
        Path("data/validation/game_version")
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
        "--steam-root",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    run_synthetic_tests()

    if args.live:

        run_live_validation(args)


if __name__ == "__main__":
    main()
