
from __future__ import annotations

import hashlib
import json
import time

from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any

from aura.knowledge.catalogue import KnowledgeCatalogue


MISSING = object()


def canonical_json(value: Any) -> str:

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def content_hash(value: Any) -> str:

    return hashlib.sha256(
        canonical_json(value).encode("utf-8")
    ).hexdigest()


def escape_pointer(value: str) -> str:

    return value.replace("~", "~0").replace("/", "~1")


@dataclass(frozen=True)
class FieldChange:

    path: str
    operation: str
    category: str
    previous_value: Any = None
    current_value: Any = None

    def to_dict(self) -> dict:

        return asdict(self)


@dataclass(frozen=True)
class EntityChange:

    entity_type: str
    entity_id: int
    entity_name: str
    operation: str
    previous_hash: str | None
    current_hash: str | None
    fields: tuple[FieldChange, ...] = ()

    def to_dict(self) -> dict:

        return asdict(self)


class SnapshotComparator:

    SCHEMA_VERSION = "1.0"

    @staticmethod
    def classify_field(path: str) -> str:

        parts = [
            part.casefold()
            for part in path.split("/")
            if part
        ]

        if not parts:
            return "structural"

        if parts[0] == "metadata":
            return "metadata"

        # Existing classification rules continue below.

        if "popular_items" in parts:
            return "popularity"

        if any(
            part == "images"
            or "image" in part
            or part.endswith("_icon")
            or part == "icon"
            for part in parts
        ):
            return "visual"

        if any(
            part in {
                "cost",
                "price",
                "item_tier",
                "shopable",
                "item_slot_type",
            }
            for part in parts
        ):
            return "economy"

        if any(
            part in {
                "description",
                "tooltip",
                "display_name",
                "name",
                "lore",
            }
            for part in parts
        ):
            return "descriptive"

        if any(
            part in {
                "starting_stats",
                "scaling_stats",
                "properties",
                "weapon_info",
                "items",
                "abilities",
                "ability_properties",
                "disabled",
            }
            for part in parts
        ):
            return "gameplay"

        if any(
            token in part
            for part in parts
            for token in (
                "damage",
                "cooldown",
                "duration",
                "health",
                "speed",
                "resistance",
                "radius",
                "scaling",
                "stamina",
            )
        ):
            return "gameplay"

        return "other"

    def compare_fields(
        self,
        previous: Any,
        current: Any,
        path: str = "",
    ) -> list[FieldChange]:

        if previous is MISSING:

            return [
                FieldChange(
                    path=path,
                    operation="added",
                    category=self.classify_field(path),
                    current_value=current,
                )
            ]

        if current is MISSING:

            return [
                FieldChange(
                    path=path,
                    operation="removed",
                    category=self.classify_field(path),
                    previous_value=previous,
                )
            ]

        if canonical_json(previous) == canonical_json(current):

            return []

        if isinstance(previous, dict) and isinstance(current, dict):

            changes = []

            keys = sorted(
                set(previous) | set(current)
            )

            for key in keys:

                child_path = (
                    f"{path}/{escape_pointer(key)}"
                )

                changes.extend(
                    self.compare_fields(
                        previous.get(key, MISSING),
                        current.get(key, MISSING),
                        child_path,
                    )
                )

            return changes

        # Lists are compared as complete values.
        # Their ordering may carry gameplay meaning.

        return [
            FieldChange(
                path=path,
                operation="modified",
                category=self.classify_field(path),
                previous_value=previous,
                current_value=current,
            )
        ]

    @staticmethod
    def index_records(
        records: list[dict],
        identity_field: str,
    ) -> dict[int, dict]:

        indexed = {}

        for record in records:

            identity = record.get(identity_field)

            if type(identity) is not int:

                raise ValueError(
                    f"Invalid identity: {identity}"
                )

            if identity in indexed:

                raise ValueError(
                    f"Duplicate identity: {identity}"
                )

            indexed[identity] = record

        return indexed

    def compare_entities(
        self,
        previous_records: list[dict],
        current_records: list[dict],
        entity_type: str,
        identity_field: str = "id",
    ) -> tuple[dict, list[EntityChange]]:

        previous = self.index_records(
            previous_records,
            identity_field,
        )

        current = self.index_records(
            current_records,
            identity_field,
        )

        changes = []

        counts = {
            "previous_count": len(previous),
            "current_count": len(current),
            "added": 0,
            "removed": 0,
            "modified": 0,
            "unchanged": 0,
        }

        identities = sorted(
            set(previous) | set(current)
        )

        for identity in identities:

            old = previous.get(identity)
            new = current.get(identity)

            old_hash = (
                content_hash(old)
                if old is not None
                else None
            )

            new_hash = (
                content_hash(new)
                if new is not None
                else None
            )

            if old_hash == new_hash:

                counts["unchanged"] += 1
                continue

            if old is None:

                operation = "added"

                fields = self.compare_fields(
                    MISSING,
                    new,
                )

            elif new is None:

                operation = "removed"

                fields = self.compare_fields(
                    old,
                    MISSING,
                )

            else:

                operation = "modified"

                fields = self.compare_fields(
                    old,
                    new,
                )

            counts[operation] += 1

            record = new if new is not None else old

            name = (
                record.get("name")
                or record.get("class_name")
                or str(identity)
            )

            changes.append(
                EntityChange(
                    entity_type=entity_type,
                    entity_id=identity,
                    entity_name=name,
                    operation=operation,
                    previous_hash=old_hash,
                    current_hash=new_hash,
                    fields=tuple(fields),
                )
            )

        return counts, changes

    @staticmethod
    def catalogue_content(
        catalogue: KnowledgeCatalogue,
    ) -> dict:

        return {
            "heroes": sorted(
                catalogue.heroes,
                key=lambda record: record["id"],
            ),
            "items": sorted(
                catalogue.items,
                key=lambda record: record["id"],
            ),
            "ranks": sorted(
                catalogue.ranks,
                key=lambda record: record["tier"],
            ),
        }

    def compare(
        self,
        previous: KnowledgeCatalogue,
        current: KnowledgeCatalogue,
    ) -> dict:

        started = time.perf_counter()

        summaries = {}
        changes = []

        datasets = (
            (
                "heroes",
                "hero",
                previous.heroes,
                current.heroes,
                "id",
            ),
            (
                "items",
                "item",
                previous.items,
                current.items,
                "id",
            ),
            (
                "ranks",
                "rank",
                previous.ranks,
                current.ranks,
                "tier",
            ),
        )

        for (
            group,
            entity_type,
            old_records,
            new_records,
            identity_field,
        ) in datasets:

            counts, entity_changes = (
                self.compare_entities(
                    old_records,
                    new_records,
                    entity_type,
                    identity_field,
                )
            )

            summaries[group] = counts

            changes.extend(entity_changes)

        category_counts = Counter(
            field.category
            for change in changes
            for field in change.fields
        )

        operation_counts = Counter(
            change.operation
            for change in changes
        )

        previous_hash = content_hash(
            self.catalogue_content(previous)
        )

        current_hash = content_hash(
            self.catalogue_content(current)
        )

        metadata_changes = self.compare_fields(
            previous.metadata,
            current.metadata,
            "/metadata",
        )

        return {
            "schema_version": self.SCHEMA_VERSION,
            "summary": {
                "content_identical": (
                    previous_hash == current_hash
                ),
                "previous_content_hash": previous_hash,
                "current_content_hash": current_hash,
                "changed_entities": len(changes),
                "added": operation_counts["added"],
                "removed": operation_counts["removed"],
                "modified": operation_counts["modified"],
                "changed_fields": sum(
                    len(change.fields)
                    for change in changes
                ),
                "metadata_changed": bool(metadata_changes),
                "categories": dict(
                    sorted(category_counts.items())
                ),
                "patch_change_confirmed": False,
                "processing_ms": round(
                    (time.perf_counter() - started)
                    * 1000,
                    4,
                ),
            },
            "datasets": summaries,
            "changes": [
                change.to_dict()
                for change in changes
            ],
            "metadata_changes": [
                change.to_dict()
                for change in metadata_changes
            ],
        }
