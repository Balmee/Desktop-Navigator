
from __future__ import annotations

import argparse
import io
import json
import tempfile

from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from aura.knowledge.database import KnowledgeDatabase

from aura.knowledge.visual_assets import (
    VisualAssetManager,
    AssetReference,
    validate_asset_url,
    MAXIMUM_FILE_BYTES,
)

from test_knowledge_database import make_catalogue


TEST_URL = (
    "https://assets-bucket.deadlock-api.com/"
    "test/reference.png"
)


def make_image():

    buffer = io.BytesIO()

    Image.new(
        "RGBA",
        (64, 64),
        (100, 150, 200, 255),
    ).save(
        buffer,
        format="PNG",
    )

    return buffer.getvalue()


def expect_error(callback):

    try:

        callback()

    except Exception:

        return

    raise AssertionError(
        "Expected an exception."
    )


def run_synthetic_tests():

    print("\n========== VISUAL ASSET TESTS ==========\n")
    image_data = make_image()

    svg_data = b"""
    <svg xmlns="http://www.w3.org/2000/svg"
        width="64"
        height="64"
        viewBox="0 0 64 64">
        <circle cx="32" cy="32" r="24"
                fill="#ffffff"/>
    </svg>
    """

    png_data = VisualAssetManager._normalise_image(
        svg_data,
        "https://assets-bucket.deadlock-api.com/test.svg",
    )

    svg_inspection = VisualAssetManager.inspect_image(
        png_data
    )

    assert svg_inspection["format"] == "PNG"
    assert svg_inspection["width"] == 256
    assert svg_inspection["height"] == 256

    print("PASS: SVG rasterisation")


    unsafe_svg = b"""
    <svg xmlns="http://www.w3.org/2000/svg">
        <image href="https://example.com/image.png"/>
    </svg>
    """

    expect_error(
        lambda: VisualAssetManager._normalise_image(
            unsafe_svg,
            "https://assets-bucket.deadlock-api.com/test.svg",
        )
    )

    print("PASS: External SVG resource rejection")


    assert VisualAssetManager._normalise_image(
        image_data,
        TEST_URL,
    ) == image_data

    print("PASS: Original raster preservation")

    inspected = VisualAssetManager.inspect_image(
        image_data
    )

    assert inspected["width"] == 64
    assert inspected["height"] == 64
    assert inspected["format"] == "PNG"

    print("PASS: Valid image inspection")

    expect_error(
        lambda: VisualAssetManager.inspect_image(
            b"not an image"
        )
    )

    print("PASS: Invalid image rejection")

    expect_error(
        lambda: VisualAssetManager.inspect_image(
            b""
        )
    )

    print("PASS: Empty image rejection")

    expect_error(
        lambda: VisualAssetManager.inspect_image(
            b"x" * (MAXIMUM_FILE_BYTES + 1)
        )
    )

    print("PASS: Oversized file rejection")

    validate_asset_url(TEST_URL)

    print("PASS: Approved asset host")

    expect_error(
        lambda: validate_asset_url(
            "https://example.com/image.png"
        )
    )

    print("PASS: Unapproved host rejection")

    expect_error(
        lambda: validate_asset_url(
            TEST_URL.replace("https:", "http:")
        )
    )

    print("PASS: Insecure protocol rejection")

    expect_error(
        lambda: validate_asset_url(
            "https://assets-bucket.deadlock-api.com"
            "@example.com/image.png"
        )
    )

    print("PASS: Misleading URL rejection")

    with tempfile.TemporaryDirectory() as directory:

        root = Path(directory)

        catalogue = make_catalogue()

        with KnowledgeDatabase(
            root / "test.sqlite3"
        ) as database:

            database.import_catalogue(catalogue)

            # Add reference imagery to the
            # synthetic database records.

            hero = database.get_hero(1)

            hero["images"] = {
                "icon_image_small": TEST_URL,
                "minimap_image": TEST_URL,
            }

            item = database.get_item(20)

            item["image"] = TEST_URL

            with database.connection:

                database.connection.execute(
                    """
                    UPDATE heroes
                    SET raw_json = ?
                    WHERE id = ?
                    """,
                    (json.dumps(hero), 1),
                )

                database.connection.execute(
                    """
                    UPDATE items
                    SET raw_json = ?
                    WHERE id = ?
                    """,
                    (json.dumps(item), 20),
                )

                metadata = database.get_metadata()[
                    "catalogue_metadata"
                ]

                metadata["content_hash"] = (
                    "synthetic-test-hash"
                )

                database.connection.execute(
                    """
                    UPDATE metadata
                    SET value = ?
                    WHERE key = 'catalogue_metadata'
                    """,
                    (json.dumps(metadata),),
                )

            manager = VisualAssetManager(
                database,
                root / "assets",
                workers=2,
            )

            references = manager.discover_assets()

            assert len(references) == 3

            assert len({
                reference.asset_id
                for reference in references
            }) == 3

            print("PASS: Asset discovery and identity")

            expect_error(
                lambda: manager._safe_path(
                    "../outside.png"
                )
            )

            print("PASS: Path traversal rejection")

            with patch.object(
                manager,
                "_download",
                return_value=image_data,
            ) as download:

                report = manager.synchronise()

                assert report["passed"]
                assert report["downloaded"] == 3
                assert download.call_count == 3

            print("PASS: Initial asset synchronisation")

            assert manager.verify_library()["passed"]

            print("PASS: Manifest and image integrity")

            hero_assets = manager.get_assets(
                "hero",
                1,
            )

            assert len(hero_assets) == 2

            assert len(
                manager.get_assets("item", 20)
            ) == 1

            print("PASS: Entity-to-asset retrieval")

            with patch.object(
                manager,
                "_download",
                side_effect=AssertionError(
                    "Unexpected network request."
                ),
            ) as download:

                report = manager.synchronise(
                    offline=True
                )

                assert report["passed"]
                assert report["cached"] == 3
                assert download.call_count == 0

            print("PASS: Offline synchronisation")

            complete_manifest = manager._load_manifest()

            partial_manifest = {
                **complete_manifest,
                "complete": False,
            }

            partial_path = (
                manager.root / "manifest.partial.json"
            )

            partial_path.write_text(
                json.dumps(partial_manifest),
                encoding="utf-8",
            )

            manager.manifest_path.unlink()

            with patch.object(
                manager,
                "_download",
                side_effect=AssertionError(
                    "Unexpected network request."
                ),
            ) as download:

                report = manager.synchronise(
                    offline=True
                )

                assert report["passed"]
                assert report["cached"] == 3
                assert report["downloaded"] == 0
                assert download.call_count == 0

            assert manager.manifest_path.exists()
            assert not partial_path.exists()
            assert manager.verify_library()["passed"]

            print("PASS: Partial manifest recovery")

            path = manager._safe_path(
                hero_assets[0]["local_path"]
            )

            path.write_bytes(b"corrupted image")

            integrity = manager.verify_library()

            assert not integrity["passed"]
            assert len(
                integrity["invalid_assets"]
            ) == 1

            print("PASS: Corruption detection")

            with patch.object(
                manager,
                "_download",
                return_value=image_data,
            ) as download:

                report = manager.synchronise()

                assert report["passed"]
                assert report["downloaded"] == 1
                assert report["cached"] == 2
                assert download.call_count == 1

            print("PASS: Selective corruption repair")

            original_manifest = (
                manager.manifest_path.read_bytes()
            )

            with patch.object(
                manager,
                "_download",
                side_effect=RuntimeError(
                    "Simulated network failure"
                ),
            ):

                report = manager.synchronise(
                    refresh=True
                )

                assert not report["passed"]
                assert report["failed"] == 3

            assert (
                manager.manifest_path.read_bytes()
                == original_manifest
            )

            assert manager.verify_library()["passed"]

            print("PASS: Failed refresh preserves library")

            expect_error(
                lambda: manager.synchronise(
                    offline=True,
                    refresh=True,
                )
            )

            print("PASS: Invalid mode rejection")

            path.unlink()

            report = manager.synchronise(
                offline=True
            )

            assert not report["passed"]
            assert report["missing"] == 1

            print("PASS: Missing offline asset detection")

    print("\nAll 19 synthetic asset tests passed.")


def run_live_validation(args):

    with KnowledgeDatabase(
        args.database
    ) as database:

        manager = VisualAssetManager(
            database,
            args.assets,
            workers=args.workers,
        )

        references = manager.discover_assets()

        categories = Counter(
            reference.entity_type
            for reference in references
        )

        entity_coverage = {}

        for category in (
            "hero",
            "ability",
            "weapon",
            "item",
        ):

            entity_coverage[category] = len({
                reference.entity_id
                for reference in references
                if reference.entity_type == category
            })

        print("\n========== ASSET DISCOVERY ==========\n")

        print(json.dumps({
            "total_references": len(references),
            "categories": dict(categories),
            "entities_with_references": entity_coverage,
        }, indent=4))

        if args.discover_only:

            print("\nDiscovery complete.")
            return

        print("\n========== SYNCHRONISATION ==========\n")

        report = manager.synchronise(
            offline=args.offline,
            refresh=args.refresh,
        )

        integrity = manager.verify_library()

        report["integrity"] = integrity

        report["entities_with_references"] = (
            entity_coverage
        )

        report["database_counts"] = (
            database.get_summary()
        )

        report["passed"] = (
            report["passed"]
            and integrity["passed"]
        )

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        directory = (
            Path("data/validation/visual_assets")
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

        print(json.dumps(
            report,
            indent=4,
            ensure_ascii=False,
        ))

        print("\nReport:", report_path)

        if not report["passed"]:

            raise SystemExit(1)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
    )

    parser.add_argument(
        "--discover-only",
        action="store_true",
    )

    parser.add_argument(
        "--offline",
        action="store_true",
    )

    parser.add_argument(
        "--refresh",
        action="store_true",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=4,
    )

    parser.add_argument(
        "--database",
        type=Path,
        default=Path(
            "data/knowledge/deadlock.sqlite3"
        ),
    )

    parser.add_argument(
        "--assets",
        type=Path,
        default=Path(
            "data/knowledge/assets"
        ),
    )

    args = parser.parse_args()

    run_synthetic_tests()

    if args.live:

        run_live_validation(args)


if __name__ == "__main__":
    main()
