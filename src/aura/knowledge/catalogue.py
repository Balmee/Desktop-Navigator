
from __future__ import annotations

import math
import re

from collections import Counter, defaultdict
from copy import deepcopy
from typing import Any


class KnowledgeValidationError(ValueError):
    """Invalid or inconsistent knowledge data."""


def normalise_name(value: str) -> str:
    return re.sub(
        r"[^a-z0-9]+",
        "",
        value.casefold(),
    )


class KnowledgeCatalogue:

    SCHEMA_VERSION = "1.0"

    BUILD_PHASES = (
        "early_game",
        "mid_game",
        "late_game",
    )

    def __init__(
        self,
        heroes: list[dict],
        items: list[dict],
        ranks: list[dict],
        metadata: dict | None = None,
    ) -> None:

        self.heroes = deepcopy(heroes)
        self.items = deepcopy(items)
        self.ranks = deepcopy(ranks)
        self.metadata = deepcopy(metadata or {})

        self.heroes_by_id = self._index_unique(
            self.heroes,
            "id",
            "heroes",
        )

        self.items_by_id = self._index_unique(
            self.items,
            "id",
            "items",
        )

        self.heroes_by_class = self._index_unique(
            self.heroes,
            "class_name",
            "heroes",
        )

        self.items_by_class = self._index_unique(
            self.items,
            "class_name",
            "items",
        )

        self.ranks_by_tier = self._index_unique(
            self.ranks,
            "tier",
            "ranks",
        )

        self.heroes_by_name = self._index_names(
            self.heroes
        )

        self.items_by_name = self._index_names(
            self.items
        )

        self.abilities = [
            item for item in self.items
            if item.get("type") == "ability"
        ]

        self.shop_items = [
            item for item in self.items
            if self.is_shop_item(item)
        ]

    @staticmethod
    def _index_unique(
        records: list[dict],
        key: str,
        label: str,
    ) -> dict:

        if not isinstance(records, list) or not records:
            raise KnowledgeValidationError(
                f"{label} must be a non-empty list."
            )

        index = {}

        for record in records:

            if not isinstance(record, dict):
                raise KnowledgeValidationError(
                    f"Invalid record in {label}."
                )

            value = record.get(key)

            expected_type = (
                str if key == "class_name" else int
            )

            if (
                type(value) is not expected_type
                or (
                    isinstance(value, str)
                    and not value.strip()
                )
            ):
                raise KnowledgeValidationError(
                    f"Invalid {key} in {label}: {value}"
                )

            if value in index:
                raise KnowledgeValidationError(
                    f"Duplicate {key} in {label}: {value}"
                )

            index[value] = record

        return index

    @staticmethod
    def _index_names(
        records: list[dict],
    ) -> dict:

        index = defaultdict(list)

        for record in records:

            name = record.get("name")

            if isinstance(name, str) and name.strip():

                key = normalise_name(name)

                if key:
                    index[key].append(record)

        return dict(index)

    @staticmethod
    def is_shop_item(item: dict) -> bool:

        cost = item.get("cost")

        return (
            item.get("type") != "ability"
            and item.get("shopable") is True
            and item.get("disabled") is not True
            and type(cost) in (int, float)
            and math.isfinite(cost)
            and cost >= 0
        )

    @staticmethod
    def _resolve(
        identifier: int | str,
        id_index: dict,
        class_index: dict,
        name_index: dict,
    ) -> dict | None:

        if type(identifier) is int:
            return id_index.get(identifier)

        if not isinstance(identifier, str):
            raise TypeError(
                "Identifier must be an integer or string."
            )

        identifier = identifier.strip()

        if identifier in class_index:
            return class_index[identifier]

        if identifier.isdigit():

            record = id_index.get(int(identifier))

            if record is not None:
                return record

        matches = name_index.get(
            normalise_name(identifier),
            [],
        )

        if len(matches) > 1:
            raise KnowledgeValidationError(
                f"Ambiguous name: {identifier}. "
                "Use an ID or class name."
            )

        return matches[0] if matches else None

    def get_hero(
        self,
        identifier: int | str,
    ) -> dict | None:

        return deepcopy(self._resolve(
            identifier,
            self.heroes_by_id,
            self.heroes_by_class,
            self.heroes_by_name,
        ))

    def get_item(
        self,
        identifier: int | str,
    ) -> dict | None:

        return deepcopy(self._resolve(
            identifier,
            self.items_by_id,
            self.items_by_class,
            self.items_by_name,
        ))

    def get_rank(self, tier: int) -> dict | None:

        return deepcopy(
            self.ranks_by_tier.get(tier)
        )

    def _require_hero(
        self,
        identifier: int | str,
    ) -> dict:

        hero = self.get_hero(identifier)

        if hero is None:
            raise KeyError(
                f"Unknown hero: {identifier}"
            )

        return hero

    def get_hero_abilities(
        self,
        identifier: int | str,
    ) -> list[dict]:

        hero = self._require_hero(identifier)

        references = hero.get("items") or {}

        if not isinstance(references, dict):
            raise KnowledgeValidationError(
                "Hero item references must be an object."
            )

        abilities = []

        for slot in range(1, 5):

            reference = references.get(
                f"signature{slot}"
            )

            item = (
                self.items_by_class.get(reference)
                if isinstance(reference, str)
                else None
            )

            resolved = (
                item is not None
                and item.get("type") == "ability"
            )

            abilities.append({
                "slot": slot,
                "class_name": reference,
                "resolved": resolved,
                "ability": (
                    deepcopy(item)
                    if resolved else None
                ),
            })

        return abilities

    def get_popular_items(
        self,
        identifier: int | str,
        phase: str,
    ) -> list[dict]:

        if phase not in self.BUILD_PHASES:
            raise ValueError(
                f"Invalid build phase: {phase}"
            )

        hero = self._require_hero(identifier)

        popularity = hero.get("popular_items") or {}

        if not isinstance(popularity, dict):
            raise KnowledgeValidationError(
                "Invalid popularity object."
            )

        records = popularity.get(phase) or []

        if not isinstance(records, list):
            raise KnowledgeValidationError(
                "Invalid popularity records."
            )

        results = []

        for record in records:

            if not isinstance(record, dict):
                raise KnowledgeValidationError(
                    "Invalid popularity record."
                )

            item_id = record.get("item_id")
            class_name = record.get("class_name")

            item = (
                self.items_by_id.get(item_id)
                if type(item_id) is int else None
            )

            # Resolve by class name only if no ID
            # was supplied.
            if (
                item_id is None
                and isinstance(class_name, str)
            ):
                item = self.items_by_class.get(
                    class_name
                )

            # Reject contradictory identity references.
            if (
                item is not None
                and class_name is not None
                and item.get("class_name") != class_name
            ):
                item = None

            pick = record.get("pick_pct")
            win = record.get("winrate_pct")

            for value in (pick, win):

                if (
                    type(value) not in (int, float)
                    or not math.isfinite(value)
                    or not 0 <= value <= 100
                ):
                    raise KnowledgeValidationError(
                        "Invalid popularity percentage."
                    )

            results.append({
                "item_id": item_id,
                "class_name": class_name,
                "name": (
                    item.get("name")
                    if item else None
                ),
                "cost": (
                    item.get("cost")
                    if item else None
                ),
                "item_tier": (
                    item.get("item_tier")
                    if item else None
                ),
                "item_slot_type": (
                    item.get("item_slot_type")
                    if item else None
                ),
                "pick_pct": pick,
                "winrate_pct": win,
                "statistics_timestamp": (
                    popularity.get("timestamp")
                ),
                "resolved": item is not None,
                "shop_eligible": (
                    self.is_shop_item(item)
                    if item else False
                ),
            })

        return sorted(
            results,
            key=lambda record: record["pick_pct"],
            reverse=True,
        )

    def search_shop_items(
        self,
        query: str = "",
        maximum_cost: int | None = None,
        limit: int = 20,
    ) -> list[dict]:

        if limit < 1:
            raise ValueError(
                "Limit must be positive."
            )

        if maximum_cost is not None and maximum_cost < 0:
            raise ValueError(
                "Maximum cost cannot be negative."
            )

        query = query.casefold().strip()

        matches = []

        for item in self.shop_items:

            if (
                maximum_cost is not None
                and item["cost"] > maximum_cost
            ):
                continue

            searchable = " ".join([
                str(item.get("name") or ""),
                str(item.get("class_name") or ""),
                str(item.get("description") or ""),
            ]).casefold()

            if query and query not in searchable:
                continue

            matches.append(item)

        matches.sort(
            key=lambda item: (
                item["cost"],
                str(item.get("name") or ""),
            )
        )

        return deepcopy(matches[:limit])

    def get_hero_profile(
        self,
        identifier: int | str,
    ) -> dict:

        hero = self._require_hero(identifier)

        return {
            "id": hero["id"],
            "name": hero.get("name"),
            "class_name": hero["class_name"],
            "hero_type": hero.get("hero_type"),
            "description": hero.get("description"),
            "complexity": hero.get("complexity"),
            "tags": hero.get("tags"),
            "starting_stats": hero.get("starting_stats"),
            "scaling_stats": hero.get("scaling_stats"),
            "images": hero.get("images"),
            "abilities": self.get_hero_abilities(
                hero["id"]
            ),
            "popular_items": {
                phase: self.get_popular_items(
                    hero["id"],
                    phase,
                )
                for phase in self.BUILD_PHASES
            },
            "knowledge_metadata": deepcopy(
                self.metadata
            ),
        }

    def audit(self) -> dict:

        unresolved_abilities = []
        unresolved_popular_items = []

        ability_references = 0
        resolved_abilities = 0

        popularity_references = 0
        resolved_popularity = 0

        non_shop_popularity = []

        for hero in self.heroes:

            for entry in self.get_hero_abilities(
                hero["id"]
            ):

                ability_references += 1

                if entry["resolved"]:
                    resolved_abilities += 1

                else:
                    unresolved_abilities.append({
                        "hero": hero.get("name"),
                        "slot": entry["slot"],
                        "class_name": entry["class_name"],
                    })

            for phase in self.BUILD_PHASES:

                records = self.get_popular_items(
                    hero["id"],
                    phase,
                )

                for entry in records:

                    popularity_references += 1

                    if entry["resolved"]:

                        resolved_popularity += 1

                        if not entry["shop_eligible"]:
                            non_shop_popularity.append({
                                "hero": hero.get("name"),
                                "phase": phase,
                                "item_id": entry["item_id"],
                                "name": entry["name"],
                            })

                    else:

                        unresolved_popular_items.append({
                            "hero": hero.get("name"),
                            "phase": phase,
                            "item_id": entry["item_id"],
                            "class_name": entry["class_name"],
                        })

        def resolution_rate(resolved, total):

            return (
                round(resolved / total * 100, 4)
                if total else None
            )

        return {
            "schema_version": self.SCHEMA_VERSION,
            "hero_count": len(self.heroes),
            "item_count": len(self.items),
            "rank_count": len(self.ranks),
            "ability_count": len(self.abilities),
            "shop_item_count": len(self.shop_items),
            "item_types": dict(Counter(
                str(item.get("type"))
                for item in self.items
            )),
            "shop_item_categories": dict(Counter(
                str(item.get("item_slot_type"))
                for item in self.shop_items
            )),
            "shop_item_tiers": dict(Counter(
                str(item.get("item_tier"))
                for item in self.shop_items
            )),
            "ability_references": ability_references,
            "resolved_abilities": resolved_abilities,
            "ability_resolution_pct": resolution_rate(
                resolved_abilities,
                ability_references,
            ),
            "popularity_references": popularity_references,
            "resolved_popularity": resolved_popularity,
            "popularity_resolution_pct": resolution_rate(
                resolved_popularity,
                popularity_references,
            ),
            "unresolved_abilities": unresolved_abilities,
            "unresolved_popular_items": (
                unresolved_popular_items
            ),
            "non_shop_popularity": non_shop_popularity,
        }
