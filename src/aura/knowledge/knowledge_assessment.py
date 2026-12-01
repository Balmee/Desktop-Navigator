
from __future__ import annotations

import math
import time

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum

from aura.knowledge.catalogue import KnowledgeCatalogue

from aura.knowledge.game_version import GameVersion

from aura.knowledge.snapshot_comparator import (
    SnapshotComparator,
    content_hash,
)


class IntegrityStatus(str, Enum):

    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    INVALID = "invalid"


class FreshnessStatus(str, Enum):

    FRESH = "fresh"
    AGING = "aging"
    STALE = "stale"
    UNKNOWN = "unknown"


class CompatibilityStatus(str, Enum):

    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    INCOMPATIBLE = "incompatible"
    UPDATE_PENDING = "update_pending"
    GAME_UNKNOWN = "game_unknown"


class KnowledgeUsagePolicy(str, Enum):

    FULL = "full"
    QUALIFIED = "qualified"
    RESTRICTED = "restricted"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class AssessmentConfig:

    fresh_seconds: float = 24 * 3600
    stale_seconds: float = 72 * 3600

    maximum_clock_skew_seconds: float = 60

    required_sources: tuple[str, ...] = (
        "heroes",
        "items",
        "ranks",
    )

    def __post_init__(self):

        values = (
            self.fresh_seconds,
            self.stale_seconds,
            self.maximum_clock_skew_seconds,
        )

        if any(
            not math.isfinite(value)
            or value <= 0
            for value in values
        ):

            raise ValueError(
                "Assessment durations must be positive "
                "and finite."
            )

        if self.stale_seconds <= self.fresh_seconds:

            raise ValueError(
                "Stale threshold must exceed "
                "fresh threshold."
            )

        if not self.required_sources:

            raise ValueError(
                "At least one source is required."
            )

        if len(set(self.required_sources)) != len(
            self.required_sources
        ):

            raise ValueError(
                "Duplicate required sources."
            )


@dataclass(frozen=True)
class BuildAssociation:

    content_hash: str
    build_id: str
    provenance: str

    # Must only be True after external verification.
    trusted: bool = False

    def __post_init__(self):

        if (
            len(self.content_hash) != 64
            or any(
                character not in "0123456789abcdef"
                for character in self.content_hash
            )
        ):

            raise ValueError(
                "Invalid SHA-256 content hash."
            )

        if (
            not self.build_id.isascii()
            or not self.build_id.isdigit()
            or int(self.build_id) <= 0
        ):

            raise ValueError(
                "Invalid associated build ID."
            )

        if not self.provenance.strip():

            raise ValueError(
                "Association provenance is required."
            )


@dataclass(frozen=True)
class SourceFreshness:

    source: str

    status: FreshnessStatus

    age_at_snapshot_seconds: float | None = None

    current_age_seconds: float | None = None

    estimated_retrieved_at: str | None = None

    reason: str | None = None

    def to_dict(self) -> dict:

        result = asdict(self)

        result["status"] = self.status.value

        return result


@dataclass(frozen=True)
class KnowledgeAssessment:

    assessed_at: str

    content_hash: str

    installed_build_id: str | None

    associated_build_id: str | None

    association_provenance: str | None

    integrity: IntegrityStatus

    freshness: FreshnessStatus

    compatibility: CompatibilityStatus

    usage_policy: KnowledgeUsagePolicy

    snapshot_created_at: str | None

    snapshot_age_seconds: float | None

    sources: tuple[SourceFreshness, ...]

    reasons: tuple[str, ...]

    processing_ms: float

    @property
    def patch_verified(self) -> bool:

        return (
            self.compatibility
            == CompatibilityStatus.VERIFIED
            and self.integrity
            == IntegrityStatus.VERIFIED
        )

    @property
    def knowledge_available(self) -> bool:

        return (
            self.usage_policy
            != KnowledgeUsagePolicy.BLOCKED
        )

    @property
    def exact_statistics_allowed(self) -> bool:

        return (
            self.usage_policy
            == KnowledgeUsagePolicy.FULL
        )

    def to_dict(self) -> dict:

        return {
            "assessed_at": self.assessed_at,
            "content_hash": self.content_hash,
            "installed_build_id": self.installed_build_id,
            "associated_build_id": self.associated_build_id,
            "association_provenance": (
                self.association_provenance
            ),
            "integrity": self.integrity.value,
            "freshness": self.freshness.value,
            "compatibility": self.compatibility.value,
            "usage_policy": self.usage_policy.value,
            "snapshot_created_at": self.snapshot_created_at,
            "snapshot_age_seconds": self.snapshot_age_seconds,
            "sources": [
                source.to_dict()
                for source in self.sources
            ],
            "reasons": list(self.reasons),
            "processing_ms": self.processing_ms,
            "patch_verified": self.patch_verified,
            "knowledge_available": self.knowledge_available,
            "exact_statistics_allowed": (
                self.exact_statistics_allowed
            ),
        }


class KnowledgeAssessmentEngine:

    def __init__(
        self,
        config: AssessmentConfig | None = None,
    ):

        self.config = config or AssessmentConfig()

    @staticmethod
    def parse_datetime(value) -> datetime | None:

        if not isinstance(value, str):

            return None

        try:

            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

        except (ValueError, OverflowError):

            return None

        if parsed.tzinfo is None:

            return None

        return parsed.astimezone(timezone.utc)

    @staticmethod
    def parse_age(value) -> float | None:

        if type(value) not in (int, float):

            return None

        try:

            age = float(value)

        except (ValueError, OverflowError):

            return None

        if not math.isfinite(age) or age < 0:

            return None

        return age

    def classify_age(
        self,
        age_seconds: float,
    ) -> FreshnessStatus:

        if age_seconds <= self.config.fresh_seconds:

            return FreshnessStatus.FRESH

        if age_seconds <= self.config.stale_seconds:

            return FreshnessStatus.AGING

        return FreshnessStatus.STALE

    def assess_source(
        self,
        name: str,
        source_metadata,
        snapshot_created_at: datetime | None,
        now: datetime,
    ) -> SourceFreshness:

        if not isinstance(source_metadata, dict):

            return SourceFreshness(
                source=name,
                status=FreshnessStatus.UNKNOWN,
                reason="Source metadata unavailable.",
            )

        if snapshot_created_at is None:

            return SourceFreshness(
                source=name,
                status=FreshnessStatus.UNKNOWN,
                reason="Snapshot timestamp unavailable.",
            )

        age_at_snapshot = self.parse_age(
            source_metadata.get("age_seconds")
        )

        if age_at_snapshot is None:

            return SourceFreshness(
                source=name,
                status=FreshnessStatus.UNKNOWN,
                reason="Invalid or missing source age.",
            )

        elapsed = (
            now - snapshot_created_at
        ).total_seconds()

        if elapsed < (
            -self.config.maximum_clock_skew_seconds
        ):

            return SourceFreshness(
                source=name,
                status=FreshnessStatus.UNKNOWN,
                reason="Snapshot timestamp is in the future.",
            )

        current_age = (
            age_at_snapshot + max(0.0, elapsed)
        )

        if not math.isfinite(current_age):

            return SourceFreshness(
                source=name,
                status=FreshnessStatus.UNKNOWN,
                reason="Invalid calculated source age.",
            )

        try:

            retrieved_at = datetime.fromtimestamp(
                snapshot_created_at.timestamp()
                - age_at_snapshot,
                tz=timezone.utc,
            ).isoformat()

        except (ValueError, OverflowError, OSError):

            retrieved_at = None

        return SourceFreshness(
            source=name,
            status=self.classify_age(current_age),
            age_at_snapshot_seconds=round(
                age_at_snapshot, 4
            ),
            current_age_seconds=round(
                current_age, 4
            ),
            estimated_retrieved_at=retrieved_at,
        )

    @staticmethod
    def aggregate_freshness(
        sources: tuple[SourceFreshness, ...],
    ) -> FreshnessStatus:

        statuses = {
            source.status
            for source in sources
        }

        if FreshnessStatus.STALE in statuses:

            return FreshnessStatus.STALE

        if FreshnessStatus.UNKNOWN in statuses:

            return FreshnessStatus.UNKNOWN

        if FreshnessStatus.AGING in statuses:

            return FreshnessStatus.AGING

        if statuses == {FreshnessStatus.FRESH}:

            return FreshnessStatus.FRESH

        return FreshnessStatus.UNKNOWN

    @staticmethod
    def assess_integrity(
        actual_hash: str,
        expected_hash: str | None,
    ) -> IntegrityStatus:

        if expected_hash is None:

            return IntegrityStatus.UNVERIFIED

        if actual_hash != expected_hash:

            return IntegrityStatus.INVALID

        return IntegrityStatus.VERIFIED

    @staticmethod
    def assess_compatibility(
        game_version: GameVersion,
        actual_hash: str,
        association: BuildAssociation | None,
    ) -> CompatibilityStatus:

        if (
            not game_version.detected
            or not game_version.installation_exists
            or not game_version.build_id
        ):

            return CompatibilityStatus.GAME_UNKNOWN

        if game_version.update_pending is True:

            return CompatibilityStatus.UPDATE_PENDING

        if association is None:

            return CompatibilityStatus.UNVERIFIED

        if not association.trusted:

            return CompatibilityStatus.UNVERIFIED

        if association.content_hash != actual_hash:

            return CompatibilityStatus.UNVERIFIED

        if association.build_id != game_version.build_id:

            return CompatibilityStatus.INCOMPATIBLE

        return CompatibilityStatus.VERIFIED

    @staticmethod
    def determine_usage_policy(
        integrity: IntegrityStatus,
        freshness: FreshnessStatus,
        compatibility: CompatibilityStatus,
    ) -> KnowledgeUsagePolicy:

        if integrity == IntegrityStatus.INVALID:

            return KnowledgeUsagePolicy.BLOCKED

        if compatibility in (
            CompatibilityStatus.INCOMPATIBLE,
            CompatibilityStatus.UPDATE_PENDING,
        ):

            return KnowledgeUsagePolicy.RESTRICTED

        if freshness in (
            FreshnessStatus.STALE,
            FreshnessStatus.UNKNOWN,
        ):

            return KnowledgeUsagePolicy.RESTRICTED

        if (
            integrity == IntegrityStatus.VERIFIED
            and freshness == FreshnessStatus.FRESH
            and compatibility
            == CompatibilityStatus.VERIFIED
        ):

            return KnowledgeUsagePolicy.FULL

        return KnowledgeUsagePolicy.QUALIFIED

    def assess(
        self,
        catalogue: KnowledgeCatalogue,
        game_version: GameVersion,
        expected_content_hash: str | None = None,
        association: BuildAssociation | None = None,
        now: datetime | None = None,
    ) -> KnowledgeAssessment:

        started = time.perf_counter()

        now = now or datetime.now(timezone.utc)

        if now.tzinfo is None:

            raise ValueError(
                "Assessment timestamp must be "
                "timezone-aware."
            )

        now = now.astimezone(timezone.utc)

        actual_hash = content_hash(
            SnapshotComparator.catalogue_content(
                catalogue
            )
        )

        metadata = catalogue.metadata

        if not isinstance(metadata, dict):

            metadata = {}

        created_at = self.parse_datetime(
            metadata.get("created_at")
        )

        snapshot_age = None

        if created_at is not None:

            elapsed = (
                now - created_at
            ).total_seconds()

            if elapsed >= (
                -self.config.maximum_clock_skew_seconds
            ):

                snapshot_age = round(
                    max(0.0, elapsed),
                    4,
                )

        source_metadata = metadata.get("sources")

        if not isinstance(source_metadata, dict):

            source_metadata = {}

        sources = tuple(
            self.assess_source(
                name,
                source_metadata.get(name),
                created_at,
                now,
            )
            for name in self.config.required_sources
        )

        integrity = self.assess_integrity(
            actual_hash,
            expected_content_hash,
        )

        freshness = self.aggregate_freshness(
            sources
        )

        compatibility = self.assess_compatibility(
            game_version,
            actual_hash,
            association,
        )

        usage_policy = self.determine_usage_policy(
            integrity,
            freshness,
            compatibility,
        )

        reasons = []

        if integrity == IntegrityStatus.INVALID:

            reasons.append(
                "Knowledge content hash mismatch."
            )

        elif integrity == IntegrityStatus.UNVERIFIED:

            reasons.append(
                "No independent expected content hash "
                "was supplied."
            )

        if freshness != FreshnessStatus.FRESH:

            reasons.append(
                f"Knowledge freshness is {freshness.value}."
            )

        for source in sources:

            if source.reason:

                reasons.append(
                    f"{source.source}: {source.reason}"
                )

        if compatibility == CompatibilityStatus.UNVERIFIED:

            reasons.append(
                "No trusted build association exists "
                "for this knowledge content."
            )

        elif compatibility == CompatibilityStatus.INCOMPATIBLE:

            reasons.append(
                "Associated build differs from "
                "the installed build."
            )

        elif compatibility == CompatibilityStatus.UPDATE_PENDING:

            reasons.append(
                "Steam indicates a pending game update."
            )

        elif compatibility == CompatibilityStatus.GAME_UNKNOWN:

            reasons.append(
                "Installed game build could not be established."
            )

        if game_version.update_pending is None:

            reasons.append(
                "Steam update state is unknown."
            )

        return KnowledgeAssessment(
            assessed_at=now.isoformat(),
            content_hash=actual_hash,
            installed_build_id=game_version.build_id,
            associated_build_id=(
                association.build_id
                if association is not None
                else None
            ),
            association_provenance=(
                association.provenance
                if association is not None
                else None
            ),
            integrity=integrity,
            freshness=freshness,
            compatibility=compatibility,
            usage_policy=usage_policy,
            snapshot_created_at=(
                created_at.isoformat()
                if created_at is not None
                else None
            ),
            snapshot_age_seconds=snapshot_age,
            sources=sources,
            reasons=tuple(reasons),
            processing_ms=round(
                (time.perf_counter() - started) * 1000,
                4,
            ),
        )
