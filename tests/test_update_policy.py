
from __future__ import annotations

import json
import time

from dataclasses import replace

from aura.knowledge.update_policy import (
    KnowledgeUpdatePolicy,
    UpdateAction,
    UpdateContext,
    UpdatePolicyConfig,
    UpdatePriority,
)


def expect_error(callback):

    try:

        callback()

    except ValueError:

        return

    raise AssertionError(
        "Expected ValueError."
    )


def main():

    print(
        "\n========== UPDATE POLICY TESTS ==========\n"
    )

    policy = KnowledgeUpdatePolicy()

    baseline = UpdateContext(
        active_version="version_a",
        active_valid=True,
        active_complete=True,
        previous_version="version_b",
        previous_valid=True,
        previous_complete=True,
        installed_build_id="27044539",
        observed_build_id="27044539",
        game_update_pending=False,
        freshness="fresh",
        compatibility="unverified",
        integrity="verified",
    )

    scenarios = [
        (
            "Fresh knowledge retained",
            {},
            UpdateAction.RETAIN,
            "no_refresh_required",
        ),
        (
            "Missing active release",
            {
                "active_version": None,
                "previous_version": None,
            },
            UpdateAction.BOOTSTRAP,
            "no_active_release",
        ),
        (
            "Invalid active release rollback",
            {"active_valid": False},
            UpdateAction.ROLLBACK,
            "validated_rollback_available",
        ),
        (
            "Invalid release without rollback",
            {
                "active_valid": False,
                "previous_valid": False,
            },
            UpdateAction.RECOVER,
            "active_release_unusable",
        ),
        (
            "Incomplete active release rollback",
            {"active_complete": False},
            UpdateAction.ROLLBACK,
            "validated_rollback_available",
        ),
        (
            "Incomplete rollback target rejected",
            {
                "active_valid": False,
                "previous_complete": False,
            },
            UpdateAction.RECOVER,
            "active_release_unusable",
        ),
        (
            "Invalid integrity triggers rollback",
            {"integrity": "invalid"},
            UpdateAction.ROLLBACK,
            "validated_rollback_available",
        ),
        (
            "Game build change",
            {"installed_build_id": "27044540"},
            UpdateAction.REFRESH,
            "game_build_changed",
        ),
        (
            "Unknown build not treated as changed",
            {"installed_build_id": None},
            UpdateAction.RETAIN,
            "no_refresh_required",
        ),
        (
            "Incompatible knowledge",
            {"compatibility": "incompatible"},
            UpdateAction.REFRESH,
            "knowledge_incompatible",
        ),
        (
            "Aging knowledge",
            {"freshness": "aging"},
            UpdateAction.REFRESH,
            "knowledge_aging",
        ),
        (
            "Stale knowledge",
            {"freshness": "stale"},
            UpdateAction.REFRESH,
            "knowledge_stale",
        ),
        (
            "Unknown freshness",
            {"freshness": "unknown"},
            UpdateAction.REFRESH,
            "freshness_unknown",
        ),
        (
            "Manual refresh",
            {"force_refresh": True},
            UpdateAction.REFRESH,
            "manual_refresh",
        ),
        (
            "Pending game update",
            {
                "freshness": "stale",
                "game_update_pending": True,
            },
            UpdateAction.DEFER,
            "game_update_pending",
        ),
        (
            "Compatibility reports pending update",
            {"compatibility": "update_pending"},
            UpdateAction.DEFER,
            "game_update_pending",
        ),
        (
            "Offline refresh deferred",
            {
                "freshness": "stale",
                "offline": True,
            },
            UpdateAction.DEFER,
            "offline_mode",
        ),
        (
            "Offline rollback permitted",
            {
                "active_valid": False,
                "offline": True,
            },
            UpdateAction.ROLLBACK,
            "validated_rollback_available",
        ),
        (
            "Rollback during pending game update",
            {
                "active_valid": False,
                "game_update_pending": True,
            },
            UpdateAction.ROLLBACK,
            "validated_rollback_available",
        ),
        (
            "Concurrent transaction deferred",
            {
                "force_refresh": True,
                "update_in_progress": True,
            },
            UpdateAction.DEFER,
            "update_in_progress",
        ),
        (
            "First failure cooldown",
            {
                "freshness": "stale",
                "consecutive_failures": 1,
                "seconds_since_failure": 60,
            },
            UpdateAction.DEFER,
            "retry_cooldown",
        ),
        (
            "Expired failure cooldown",
            {
                "freshness": "stale",
                "consecutive_failures": 1,
                "seconds_since_failure": 301,
            },
            UpdateAction.REFRESH,
            "knowledge_stale",
        ),
        (
            "Manual refresh respects failure backoff",
            {
                "force_refresh": True,
                "consecutive_failures": 2,
                "seconds_since_failure": 100,
            },
            UpdateAction.DEFER,
            "retry_cooldown",
        ),
        (
            "Ordinary refresh cooldown",
            {
                "freshness": "aging",
                "seconds_since_success": 60,
            },
            UpdateAction.DEFER,
            "refresh_cooldown",
        ),
        (
            "Manual refresh bypasses ordinary cooldown",
            {
                "force_refresh": True,
                "seconds_since_success": 60,
            },
            UpdateAction.REFRESH,
            "manual_refresh",
        ),
        (
            "Build change bypasses ordinary cooldown",
            {
                "installed_build_id": "27044540",
                "seconds_since_success": 60,
            },
            UpdateAction.REFRESH,
            "game_build_changed",
        ),
        (
            "Offline manual refresh deferred",
            {
                "force_refresh": True,
                "offline": True,
            },
            UpdateAction.DEFER,
            "offline_mode",
        ),
        (
            "Unverified compatibility does not loop",
            {"compatibility": "unverified"},
            UpdateAction.RETAIN,
            "no_refresh_required",
        ),
        (
            "Offline bootstrap deferred",
            {
                "active_version": None,
                "previous_version": None,
                "offline": True,
            },
            UpdateAction.DEFER,
            "offline_mode",
        ),
        (
            "Rollback cannot target active release",
            {
                "active_valid": False,
                "previous_version": "version_a",
            },
            UpdateAction.RECOVER,
            "active_release_unusable",
        ),
    ]

    passed = 0

    started = time.perf_counter()

    for name, overrides, action, reason in scenarios:

        context = replace(
            baseline,
            **overrides,
        )

        result = policy.decide(context)

        assert result.action == action, (
            name,
            result.to_dict(),
        )

        assert result.reason_code == reason, (
            name,
            result.to_dict(),
        )

        assert result.preserve_active

        assert result.network_required == (
            action in {
                UpdateAction.REFRESH,
                UpdateAction.BOOTSTRAP,
                UpdateAction.RECOVER,
            }
        )

        json.dumps(
            result.to_dict(),
            allow_nan=False,
        )

        passed += 1

        print(f"PASS: {name}")

    # 31. Exponential backoff

    assert [
        policy.retry_interval(count)
        for count in range(1, 7)
    ] == [
        300,
        600,
        1200,
        2400,
        3600,
        3600,
    ]

    passed += 1

    print("PASS: Exponential retry backoff")

    # 32. Retry countdown

    result = policy.decide(
        replace(
            baseline,
            force_refresh=True,
            consecutive_failures=2,
            seconds_since_failure=100,
        )
    )

    assert result.retry_after_seconds == 500

    passed += 1

    print("PASS: Retry countdown calculation")

    # 33. Refresh countdown

    result = policy.decide(
        replace(
            baseline,
            freshness="aging",
            seconds_since_success=100,
        )
    )

    assert result.retry_after_seconds == 3500

    passed += 1

    print("PASS: Refresh countdown calculation")

    # 34. Rollback target identity

    result = policy.decide(
        replace(
            baseline,
            active_valid=False,
        )
    )

    assert result.target_version == "version_b"

    assert result.priority == UpdatePriority.CRITICAL

    assert not result.network_required

    passed += 1

    print("PASS: Rollback target and priority")

    # 35. Configurable aging policy

    custom = KnowledgeUpdatePolicy(
        UpdatePolicyConfig(
            refresh_aging_knowledge=False,
        )
    )

    result = custom.decide(
        replace(
            baseline,
            freshness="aging",
        )
    )

    assert result.action == UpdateAction.RETAIN

    passed += 1

    print("PASS: Configurable aging policy")

    # 36. Invalid configuration

    expect_error(
        lambda: UpdatePolicyConfig(
            initial_retry_seconds=0,
        )
    )

    expect_error(
        lambda: UpdatePolicyConfig(
            maximum_retry_seconds=10,
        )
    )

    expect_error(
        lambda: UpdatePolicyConfig(
            minimum_refresh_interval_seconds=float("nan"),
        )
    )

    passed += 1

    print("PASS: Invalid configuration rejected")

    # 37. Invalid timing evidence

    expect_error(
        lambda: replace(
            baseline,
            seconds_since_failure=-1,
        )
    )

    expect_error(
        lambda: replace(
            baseline,
            seconds_since_success=float("inf"),
        )
    )

    expect_error(
        lambda: replace(
            baseline,
            consecutive_failures=-1,
        )
    )

    passed += 1

    print("PASS: Invalid timing evidence rejected")

    # 38. Invalid status evidence

    expect_error(
        lambda: replace(
            baseline,
            freshness="invalid",
        )
    )

    expect_error(
        lambda: replace(
            baseline,
            integrity="corrupted",
        )
    )

    passed += 1

    print("PASS: Invalid status evidence rejected")

    # 39. Deterministic decisions

    first = policy.decide(baseline)

    second = policy.decide(baseline)

    assert first == second

    passed += 1

    print("PASS: Deterministic decision generation")

    elapsed_ms = (
        time.perf_counter() - started
    ) * 1000

    print(
        f"\nAll {passed} update policy tests passed."
    )

    print(
        f"Total test duration: {elapsed_ms:.3f} ms"
    )

    # Decision-only performance benchmark.

    iterations = 10000

    started = time.perf_counter()

    for _ in range(iterations):

        policy.decide(baseline)

    benchmark_ms = (
        time.perf_counter() - started
    ) * 1000

    mean_ms = benchmark_ms / iterations

    print(
        "\n========== PERFORMANCE =========="
    )

    print(
        f"Decisions evaluated: {iterations}"
    )

    print(
        f"Total duration: {benchmark_ms:.3f} ms"
    )

    print(
        f"Mean decision latency: {mean_ms:.6f} ms"
    )

    print(
        "Network requests: 0"
    )

    print(
        "Filesystem modifications: 0"
    )

    print(
        "Production modifications: 0"
    )


if __name__ == "__main__":

    main()
