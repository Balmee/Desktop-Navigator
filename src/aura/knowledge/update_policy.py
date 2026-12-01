
from __future__ import annotations

import math

from dataclasses import asdict, dataclass
from enum import Enum


class UpdateAction(str, Enum):

    RETAIN = "retain"
    BOOTSTRAP = "bootstrap"
    REFRESH = "refresh"
    DEFER = "defer"
    ROLLBACK = "rollback"
    RECOVER = "recover"


class UpdatePriority(str, Enum):

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class UpdatePolicyConfig:

    minimum_refresh_interval_seconds: float = 3600.0

    initial_retry_seconds: float = 300.0

    maximum_retry_seconds: float = 3600.0

    refresh_aging_knowledge: bool = True

    def __post_init__(self):

        durations = (
            self.minimum_refresh_interval_seconds,
            self.initial_retry_seconds,
            self.maximum_retry_seconds,
        )

        for duration in durations:

            if (
                not math.isfinite(duration)
                or duration <= 0
            ):

                raise ValueError(
                    "Policy durations must be finite "
                    "and positive."
                )

        if (
            self.maximum_retry_seconds
            < self.initial_retry_seconds
        ):

            raise ValueError(
                "Maximum retry interval cannot be "
                "smaller than initial retry interval."
            )


@dataclass(frozen=True)
class UpdateContext:

    active_version: str | None = None

    active_valid: bool = False

    active_complete: bool = False

    previous_version: str | None = None

    previous_valid: bool = False

    previous_complete: bool = False

    installed_build_id: str | None = None

    observed_build_id: str | None = None

    game_update_pending: bool | None = None

    freshness: str = "unknown"

    compatibility: str = "unverified"

    integrity: str = "unverified"

    offline: bool = False

    force_refresh: bool = False

    update_in_progress: bool = False

    seconds_since_success: float | None = None

    seconds_since_failure: float | None = None

    consecutive_failures: int = 0

    def __post_init__(self):

        if self.freshness not in {
            "fresh",
            "aging",
            "stale",
            "unknown",
        }:

            raise ValueError(
                "Invalid freshness status."
            )

        if self.compatibility not in {
            "verified",
            "unverified",
            "incompatible",
            "update_pending",
            "game_unknown",
        }:

            raise ValueError(
                "Invalid compatibility status."
            )

        if self.integrity not in {
            "verified",
            "unverified",
            "invalid",
        }:

            raise ValueError(
                "Invalid integrity status."
            )

        for elapsed in (
            self.seconds_since_success,
            self.seconds_since_failure,
        ):

            if elapsed is not None:

                if (
                    type(elapsed) not in (int, float)
                    or not math.isfinite(elapsed)
                    or elapsed < 0
                ):

                    raise ValueError(
                        "Invalid elapsed time."
                    )

        if (
            type(self.consecutive_failures) is not int
            or self.consecutive_failures < 0
        ):

            raise ValueError(
                "Invalid consecutive failure count."
            )


@dataclass(frozen=True)
class UpdateDecision:

    action: UpdateAction

    priority: UpdatePriority

    reason_code: str

    explanation: str

    network_required: bool = False

    retry_after_seconds: float | None = None

    target_version: str | None = None

    build_changed: bool = False

    preserve_active: bool = True

    def to_dict(self) -> dict:

        result = asdict(self)

        result["action"] = self.action.value

        result["priority"] = self.priority.value

        return result


class KnowledgeUpdatePolicy:

    def __init__(
        self,
        config: UpdatePolicyConfig | None = None,
    ):

        self.config = (
            config or UpdatePolicyConfig()
        )

    def retry_interval(
        self,
        consecutive_failures: int,
    ) -> float:

        exponent = max(
            0,
            min(consecutive_failures - 1, 30),
        )

        return min(
            self.config.maximum_retry_seconds,
            self.config.initial_retry_seconds
            * (2 ** exponent),
        )

    @staticmethod
    def build_changed(
        context: UpdateContext,
    ) -> bool:

        return (
            context.installed_build_id is not None
            and context.observed_build_id is not None
            and context.installed_build_id
            != context.observed_build_id
        )

    def decide(
        self,
        context: UpdateContext,
    ) -> UpdateDecision:

        changed = self.build_changed(context)

        def decision(
            action,
            priority,
            reason_code,
            explanation,
            **kwargs,
        ):

            return UpdateDecision(
                action=action,
                priority=priority,
                reason_code=reason_code,
                explanation=explanation,
                build_changed=changed,
                **kwargs,
            )

        # 1. Never initiate overlapping transactions.

        if context.update_in_progress:

            return decision(
                UpdateAction.DEFER,
                UpdatePriority.HIGH,
                "update_in_progress",
                "Another knowledge transaction is active.",
            )

        # 2. Determine whether a complete active
        # release is available.

        active_usable = (
            context.active_version is not None
            and context.active_valid
            and context.active_complete
            and context.integrity != "invalid"
        )

        previous_usable = (
            context.previous_version is not None
            and context.previous_valid
            and context.previous_complete
            and context.previous_version
            != context.active_version
        )

        # 3. Local recovery takes priority over
        # network restrictions and refresh cooldowns.

        if not active_usable and previous_usable:

            return decision(
                UpdateAction.ROLLBACK,
                UpdatePriority.CRITICAL,
                "validated_rollback_available",
                "Restore the previous validated "
                "complete release.",
                target_version=context.previous_version,
            )

        # 4. Determine the requested operation.

        if context.active_version is None:

            requested_action = UpdateAction.BOOTSTRAP

            priority = UpdatePriority.HIGH

            reason = "no_active_release"

            explanation = (
                "No active knowledge release exists."
            )

        elif not active_usable:

            requested_action = UpdateAction.RECOVER

            priority = UpdatePriority.CRITICAL

            reason = "active_release_unusable"

            explanation = (
                "The active release is invalid "
                "or incomplete."
            )

        elif changed:

            requested_action = UpdateAction.REFRESH

            priority = UpdatePriority.HIGH

            reason = "game_build_changed"

            explanation = (
                "The installed game build differs "
                "from the build observed during "
                "knowledge registration."
            )

        elif context.compatibility == "incompatible":

            requested_action = UpdateAction.REFRESH

            priority = UpdatePriority.HIGH

            reason = "knowledge_incompatible"

            explanation = (
                "Knowledge has a confirmed "
                "build incompatibility."
            )

        elif context.force_refresh:

            requested_action = UpdateAction.REFRESH

            priority = UpdatePriority.HIGH

            reason = "manual_refresh"

            explanation = (
                "An explicit refresh was requested."
            )

        elif context.freshness == "stale":

            requested_action = UpdateAction.REFRESH

            priority = UpdatePriority.HIGH

            reason = "knowledge_stale"

            explanation = (
                "Knowledge exceeds the configured "
                "freshness threshold."
            )

        elif context.freshness == "unknown":

            requested_action = UpdateAction.REFRESH

            priority = UpdatePriority.MEDIUM

            reason = "freshness_unknown"

            explanation = (
                "Source freshness cannot be established."
            )

        elif (
            context.freshness == "aging"
            and self.config.refresh_aging_knowledge
        ):

            requested_action = UpdateAction.REFRESH

            priority = UpdatePriority.MEDIUM

            reason = "knowledge_aging"

            explanation = (
                "Knowledge is approaching its "
                "staleness threshold."
            )

        else:

            requested_action = UpdateAction.RETAIN

            priority = UpdatePriority.LOW

            reason = "no_refresh_required"

            explanation = (
                "No refresh trigger was identified."
            )

        # 5. Defer during a pending game update.
        # Local rollback has already been considered.

        if (
            context.game_update_pending is True
            or context.compatibility == "update_pending"
        ):

            return decision(
                UpdateAction.DEFER,
                UpdatePriority.HIGH,
                "game_update_pending",
                "Wait until the game update completes.",
            )

        # 6. No network operation is necessary.

        if requested_action == UpdateAction.RETAIN:

            return decision(
                requested_action,
                priority,
                reason,
                explanation,
            )

        # 7. Respect offline operation.

        if context.offline:

            return decision(
                UpdateAction.DEFER,
                priority,
                "offline_mode",
                f"{explanation} Network refresh "
                "is disabled.",
            )

        # 8. Apply exponential retry backoff.

        if (
            context.consecutive_failures > 0
            and context.seconds_since_failure
            is not None
        ):

            retry_interval = self.retry_interval(
                context.consecutive_failures
            )

            remaining = (
                retry_interval
                - context.seconds_since_failure
            )

            if remaining > 0:

                return decision(
                    UpdateAction.DEFER,
                    priority,
                    "retry_cooldown",
                    "A recent update failed. "
                    "Retry cooldown is active.",
                    retry_after_seconds=round(
                        remaining, 3
                    ),
                )

        # 9. Prevent repeated ordinary refreshes.
        # Build changes, explicit requests and recovery
        # bypass this interval, but not failure backoff.

        ordinary_refresh = (
            requested_action == UpdateAction.REFRESH
            and reason in {
                "knowledge_stale",
                "freshness_unknown",
                "knowledge_aging",
            }
        )

        if (
            ordinary_refresh
            and context.seconds_since_success
            is not None
        ):

            remaining = (
                self.config
                .minimum_refresh_interval_seconds
                - context.seconds_since_success
            )

            if remaining > 0:

                return decision(
                    UpdateAction.DEFER,
                    priority,
                    "refresh_cooldown",
                    "The minimum refresh interval "
                    "has not elapsed.",
                    retry_after_seconds=round(
                        remaining, 3
                    ),
                )

        # 10. Authorise the requested operation.

        return decision(
            requested_action,
            priority,
            reason,
            explanation,
            network_required=True,
        )
