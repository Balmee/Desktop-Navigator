
from __future__ import annotations

import argparse
import json
import tempfile
import time

from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import requests

from aura.knowledge.deadlock_api import (
    DeadlockAPIClient,
    DeadlockAPIConfig,
    DeadlockCacheError,
    DeadlockHTTPError,
)


def make_response(
    data=None,
    status_code: int = 200,
    headers: dict | None = None,
):
    response = Mock()

    response.status_code = status_code
    response.headers = headers or {}
    response.json.return_value = data

    return response


def run_synthetic_tests() -> None:
    print("\n========== SYNTHETIC TESTS ==========\n")

    heroes = [
        {"id": 1, "name": "Test Hero A"},
        {"id": 2, "name": "Test Hero B"},
    ]

    with tempfile.TemporaryDirectory() as directory:
        config = DeadlockAPIConfig(
            cache_directory=Path(directory),
            maximum_attempts=3,
            retry_delay_seconds=0.0,
            maximum_retry_wait_seconds=1.0,
        )

        session = Mock(spec=requests.Session)
        session.headers = {}

        client = DeadlockAPIClient(
            config=config,
            session=session,
        )

        # 1. Successful network retrieval
        session.get.return_value = make_response(heroes)

        result = client.get_heroes()

        assert result.source == "network"
        assert result.record_count == 2
        assert result.data == heroes

        print("PASS: Successful network retrieval")

        # 2. Persistent cache retrieval
        session.get.reset_mock()

        result = client.get_heroes()

        assert result.source == "cache"
        assert result.data == heroes
        session.get.assert_not_called()

        print("PASS: Cache retrieval")

        # 3. Offline retrieval
        result = client.get_heroes(offline=True)

        assert result.data == heroes
        session.get.assert_not_called()

        print("PASS: Offline retrieval")

        # 4. Missing offline cache
        try:
            client.get_items(offline=True)

        except DeadlockCacheError:
            pass

        else:
            raise AssertionError(
                "Expected missing cache error."
            )

        print("PASS: Missing offline cache rejection")

        # 5. Force refresh
        session.get.return_value = make_response(heroes)

        result = client.get_heroes(
            force_refresh=True
        )

        assert result.source == "network"

        print("PASS: Forced refresh")

        # 6. Rate-limit recovery
        session.get.reset_mock()

        session.get.side_effect = [
            make_response(
                status_code=429,
                headers={"Retry-After": "0"},
            ),
            make_response(heroes),
        ]

        result = client.get_heroes(
            force_refresh=True
        )

        assert result.source == "network"
        assert session.get.call_count == 2

        print("PASS: Rate-limit recovery")

        # 7. Service unavailable recovery
        session.get.reset_mock()

        session.get.side_effect = [
            make_response(
                status_code=503,
                headers={"Retry-After": "0"},
            ),
            make_response(heroes),
        ]

        result = client.get_heroes(
            force_refresh=True
        )

        assert result.source == "network"
        assert session.get.call_count == 2

        print("PASS: Service unavailable recovery")

        # 8. Network failure fallback
        session.get.side_effect = (
            requests.ConnectionError(
                "Simulated connection failure."
            )
        )

        result = client.get_heroes(
            force_refresh=True
        )

        assert result.source == "cache"
        assert result.warning is not None
        assert result.data == heroes

        print("PASS: Network failure cache fallback")

        # 9. Gateway timeout must not retry
        session.get.side_effect = None
        session.get.reset_mock()

        session.get.return_value = make_response(
            status_code=504
        )

        try:
            client.get_items(force_refresh=True)

        except DeadlockHTTPError:
            pass

        else:
            raise AssertionError(
                "Expected gateway timeout failure."
            )

        assert session.get.call_count == 1

        print("PASS: Gateway timeout handling")

        # 10. Invalid JSON rejection
        session.get.reset_mock()

        invalid_response = make_response()
        invalid_response.json.side_effect = ValueError(
            "Invalid JSON"
        )

        session.get.return_value = invalid_response

        try:
            client.get_items(force_refresh=True)

        except DeadlockHTTPError:
            pass

        else:
            raise AssertionError(
                "Expected invalid JSON rejection."
            )

        print("PASS: Invalid JSON rejection")

        # 11. Stale cache detection
        for path in Path(directory).glob("*.json"):
            payload = json.loads(
                path.read_text(encoding="utf-8")
            )

            payload["fetched_at_epoch"] = (
                time.time() - 172800
            )

            path.write_text(
                json.dumps(payload),
                encoding="utf-8",
            )

        result = client.get_heroes(offline=True)

        assert result.stale
        assert result.source == "stale_cache"

        print("PASS: Stale cache detection")

        # 12. Excessive Retry-After handling
        session.get.reset_mock()

        session.get.return_value = make_response(
            status_code=429,
            headers={"Retry-After": "120"},
        )

        result = client.get_heroes(
            force_refresh=True
        )

        assert result.source == "stale_cache"
        assert session.get.call_count == 1

        print("PASS: Excessive Retry-After handling")

        # 13. Parameter-specific cache isolation
        session.get.reset_mock()
        session.get.return_value = make_response(heroes)

        result = client.get_heroes(
            only_active=False
        )

        assert result.source == "network"
        assert session.get.call_count == 1

        assert len(
            list(Path(directory).glob("*.json"))
        ) == 2

        print("PASS: Parameter-specific cache isolation")

        client.close()

    print("\nAll 13 synthetic tests passed.")


def inspect_records(
    label: str,
    data,
) -> dict:
    if not isinstance(data, list):
        raise AssertionError(
            f"{label} endpoint did not return a list."
        )

    if not data:
        raise AssertionError(
            f"{label} endpoint returned no records."
        )

    if not all(
        isinstance(record, dict)
        for record in data
    ):
        raise AssertionError(
            f"{label} contains invalid records."
        )

    fields = sorted({
        key
        for record in data
        for key in record
    })

    names = [
        record.get("name")
        for record in data
        if record.get("name")
    ]

    return {
        "record_count": len(data),
        "fields": fields,
        "sample_names": names[:15],
        "first_record": data[0],
    }


def run_live_tests(
    offline: bool = False,
    force_refresh: bool = False,
) -> None:
    print("\n========== LIVE API VALIDATION ==========\n")

    started = time.perf_counter()

    report = {
        "mode": "offline" if offline else "online",
        "endpoints": {},
        "passed": False,
    }

    with DeadlockAPIClient() as client:
        endpoints = {
            "heroes": client.get_heroes,
            "items": client.get_items,
            "ranks": client.get_ranks,
        }

        for label, method in endpoints.items():
            print(f"Retrieving {label}...")

            result = method(
                offline=offline,
                force_refresh=force_refresh,
            )

            inspection = inspect_records(
                label,
                result.data,
            )

            report["endpoints"][label] = {
                "request": result.summary(),
                "inspection": inspection,
            }

            print(json.dumps(
                result.summary(),
                indent=4,
            ))

            print(
                "Available fields:",
                ", ".join(inspection["fields"]),
            )

            print(
                "Sample names:",
                inspection["sample_names"],
            )

            # Verify that downloaded knowledge is
            # immediately accessible without networking.
            cached = method(offline=True)

            assert cached.data == result.data

            print(
                f"PASS: {label} retrieval "
                "and offline verification\n"
            )

    report["total_processing_seconds"] = round(
        time.perf_counter() - started,
        3,
    )

    report["passed"] = True

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_directory = (
        Path("data/validation/deadlock_api")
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

    print("========== COMBINED SUMMARY ==========\n")

    summary = {
        "mode": report["mode"],
        "heroes": report["endpoints"]["heroes"][
            "inspection"
        ]["record_count"],
        "items": report["endpoints"]["items"][
            "inspection"
        ]["record_count"],
        "ranks": report["endpoints"]["ranks"][
            "inspection"
        ]["record_count"],
        "sources": {
            label: value["request"]["source"]
            for label, value
            in report["endpoints"].items()
        },
        "total_processing_seconds": report[
            "total_processing_seconds"
        ],
        "passed": report["passed"],
    }

    print(json.dumps(summary, indent=4))

    print(f"\nSaved to: {report_path}")

    print("\nAll live API tests passed.")


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
        help="Retrieve real Deadlock API data.",
    )

    parser.add_argument(
        "--offline",
        action="store_true",
        help="Validate using local cached data only.",
    )

    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Ignore fresh cache and request new data.",
    )

    args = parser.parse_args()

    if args.offline and args.force_refresh:
        parser.error(
            "--offline and --force-refresh "
            "cannot be combined."
        )

    run_synthetic_tests()

    if args.live or args.offline:
        run_live_tests(
            offline=args.offline,
            force_refresh=args.force_refresh,
        )


if __name__ == "__main__":
    main()
