
from __future__ import annotations

import json
import math
import re
import sqlite3
import time

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path


def normalise(value: str) -> str:

    return "".join(
        character
        for character in value.casefold()
        if character.isalnum()
    )


def tokenize(value: str) -> set[str]:

    return set(
        re.findall(
            r"\w+",
            value.casefold(),
        )
    )


@dataclass(frozen=True)
class KnowledgeEvidence:

    evidence_id: str

    entity_type: str

    entity_id: int

    name: str

    relevance: float

    match_type: str

    data: dict

    source: str = "local_deadlock_database"

    patch_verified: bool = False

    def to_dict(self) -> dict:

        return asdict(self)


@dataclass(frozen=True)
class RetrievalResult:

    query: str

    evidence: tuple[KnowledgeEvidence, ...]

    processing_ms: float

    warnings: tuple[str, ...] = ()

    @property
    def found(self) -> bool:

        return bool(self.evidence)

    def to_dict(self) -> dict:

        return {
            "query": self.query,
            "found": self.found,
            "evidence": [
                item.to_dict()
                for item in self.evidence
            ],
            "processing_ms": self.processing_ms,
            "warnings": list(self.warnings),
        }


class KnowledgeRetriever:

    PHASES = (
        "early_game",
        "mid_game",
        "late_game",
    )

    def __init__(
        self,
        database_path: Path | str,
        fuzzy_threshold: float = 0.78,
    ):

        self.database_path = Path(
            database_path
        ).resolve()

        if not self.database_path.is_file():

            raise FileNotFoundError(
                self.database_path
            )

        if (
            not math.isfinite(fuzzy_threshold)
            or not 0 < fuzzy_threshold <= 1
        ):

            raise ValueError(
                "Invalid fuzzy matching threshold."
            )

        self.fuzzy_threshold = fuzzy_threshold

    @contextmanager
    def _connect(self):

        uri = (
            self.database_path.as_uri()
            + "?mode=ro"
        )

        connection = sqlite3.connect(
            uri,
            uri=True,
            timeout=5.0,
        )

        connection.row_factory = sqlite3.Row

        try:

            connection.execute(
                "PRAGMA query_only = ON"
            )

            yield connection

        finally:

            connection.close()

    @staticmethod
    def _validate_limit(limit: int):

        if (
            type(limit) is not int
            or not 1 <= limit <= 100
        ):

            raise ValueError(
                "Limit must be between 1 and 100."
            )

    @staticmethod
    def _evidence(
        row,
        entity_type: str,
        relevance: float,
        match_type: str,
    ) -> KnowledgeEvidence:

        data = json.loads(
            row["raw_json"]
        )

        return KnowledgeEvidence(
            evidence_id=(
                f"{entity_type}:{row['id']}"
            ),
            entity_type=entity_type,
            entity_id=row["id"],
            name=(
                row["name"]
                or row["class_name"]
            ),
            relevance=round(relevance, 4),
            match_type=match_type,
            data=data,
        )

    def _result(
        self,
        query,
        evidence,
        started,
        warnings=(),
    ) -> RetrievalResult:

        return RetrievalResult(
            query=str(query),
            evidence=tuple(evidence),
            processing_ms=round(
                (
                    time.perf_counter()
                    - started
                ) * 1000,
                4,
            ),
            warnings=tuple(warnings),
        )

    def get_metadata(self) -> dict:

        with self._connect() as connection:

            rows = connection.execute(
                "SELECT key, value FROM metadata"
            ).fetchall()

        return {
            row["key"]: json.loads(row["value"])
            for row in rows
        }

    def _resolve(
        self,
        table: str,
        identifier: int | str,
        entity_type: str,
        shop_only: bool = False,
        limit: int = 5,
    ) -> RetrievalResult:

        started = time.perf_counter()

        self._validate_limit(limit)

        if table not in {"heroes", "items"}:

            raise ValueError(
                "Unsupported entity table."
            )

        if type(identifier) not in (int, str):

            raise TypeError(
                "Identifier must be an integer "
                "or string."
            )

        condition = (
            " WHERE shop_eligible = 1"
            if shop_only
            else ""
        )

        with self._connect() as connection:

            rows = connection.execute(
                f"""
                SELECT
                    id,
                    name,
                    class_name,
                    raw_json
                FROM {table}
                {condition}
                ORDER BY id
                """
            ).fetchall()

        if type(identifier) is int:

            evidence = [
                self._evidence(
                    row,
                    entity_type,
                    1.0,
                    "exact_id",
                )
                for row in rows
                if row["id"] == identifier
            ]

            return self._result(
                identifier,
                evidence,
                started,
                () if evidence else (
                    "No matching entity ID.",
                ),
            )

        query = normalise(identifier)

        if not query:

            return self._result(
                identifier,
                [],
                started,
                ("Empty entity query.",),
            )

        exact = []

        fuzzy = []

        for row in rows:

            names = {
                normalise(row["name"] or ""),
                normalise(row["class_name"]),
            }

            names.discard("")

            if query in names:

                exact.append(
                    self._evidence(
                        row,
                        entity_type,
                        1.0,
                        "exact_name",
                    )
                )

                continue

            if len(query) < 3:

                continue

            score = max(
                (
                    SequenceMatcher(
                        None,
                        query,
                        name,
                        autojunk=False,
                    ).ratio()
                    for name in names
                ),
                default=0.0,
            )

            if score >= self.fuzzy_threshold:

                fuzzy.append(
                    self._evidence(
                        row,
                        entity_type,
                        score,
                        "fuzzy_name",
                    )
                )

        if exact:

            return self._result(
                identifier,
                exact[:limit],
                started,
                (
                    "Multiple exact matches; "
                    "entity is ambiguous.",
                ) if len(exact) > 1 else (),
            )

        fuzzy.sort(
            key=lambda item: (
                -item.relevance,
                item.entity_id,
            )
        )

        return self._result(
            identifier,
            fuzzy[:limit],
            started,
            (
                "Fuzzy matches require confirmation.",
            ) if fuzzy else (
                "No matching entity found.",
            ),
        )

    def resolve_hero(
        self,
        identifier: int | str,
        limit: int = 5,
    ) -> RetrievalResult:

        return self._resolve(
            "heroes",
            identifier,
            "hero",
            limit=limit,
        )

    def resolve_item(
        self,
        identifier: int | str,
        shop_only: bool = True,
        limit: int = 5,
    ) -> RetrievalResult:

        return self._resolve(
            "items",
            identifier,
            "item",
            shop_only=shop_only,
            limit=limit,
        )

    def _require_hero_id(
        self,
        identifier: int | str,
    ) -> int:

        result = self.resolve_hero(identifier)

        exact = [
            evidence
            for evidence in result.evidence
            if evidence.match_type in {
                "exact_id",
                "exact_name",
            }
        ]

        if len(exact) != 1:

            raise ValueError(
                "Hero identity is unknown "
                "or ambiguous. Confirm an exact "
                "hero name or ID."
            )

        return exact[0].entity_id

    def get_abilities(
        self,
        hero: int | str,
    ) -> RetrievalResult:

        started = time.perf_counter()

        hero_id = self._require_hero_id(hero)

        with self._connect() as connection:

            rows = connection.execute(
                """
                SELECT
                    ha.slot,
                    i.id,
                    i.name,
                    i.class_name,
                    i.raw_json
                FROM hero_abilities AS ha
                JOIN items AS i
                    ON i.id = ha.ability_id
                WHERE ha.hero_id = ?
                ORDER BY ha.slot
                """,
                (hero_id,),
            ).fetchall()

        evidence = []

        for row in rows:

            data = {
                "hero_id": hero_id,
                "slot": row["slot"],
                "ability": json.loads(
                    row["raw_json"]
                ),
            }

            evidence.append(
                KnowledgeEvidence(
                    evidence_id=(
                        f"ability:{hero_id}:"
                        f"{row['slot']}"
                    ),
                    entity_type="ability",
                    entity_id=row["id"],
                    name=(
                        row["name"]
                        or row["class_name"]
                    ),
                    relevance=1.0,
                    match_type="hero_relationship",
                    data=data,
                )
            )

        return self._result(
            hero,
            evidence,
            started,
        )

    def search_items(
        self,
        query: str = "",
        maximum_cost: float | None = None,
        category: str | None = None,
        tier: int | None = None,
        limit: int = 10,
    ) -> RetrievalResult:

        started = time.perf_counter()

        self._validate_limit(limit)

        if maximum_cost is not None:

            if (
                type(maximum_cost) not in (int, float)
                or not math.isfinite(maximum_cost)
                or maximum_cost < 0
            ):

                raise ValueError(
                    "Invalid maximum item cost."
                )

        if tier is not None:

            if type(tier) is not int or tier < 1:

                raise ValueError(
                    "Invalid item tier."
                )

        conditions = [
            "shop_eligible = 1"
        ]

        parameters = []

        if maximum_cost is not None:

            conditions.append("cost <= ?")

            parameters.append(maximum_cost)

        if category is not None:

            conditions.append(
                "item_slot_type = ?"
            )

            parameters.append(
                category.casefold().strip()
            )

        if tier is not None:

            conditions.append("item_tier = ?")

            parameters.append(tier)

        where = " AND ".join(conditions)

        with self._connect() as connection:

            rows = connection.execute(
                f"""
                SELECT
                    id,
                    name,
                    class_name,
                    cost,
                    searchable_text,
                    raw_json
                FROM items
                WHERE {where}
                ORDER BY id
                """,
                parameters,
            ).fetchall()

        phrase = query.casefold().strip()

        tokens = tokenize(phrase)

        evidence = []

        for row in rows:

            name = (
                row["name"] or ""
            ).casefold()

            text = (
                row["searchable_text"] or ""
            ).casefold()

            if not phrase:

                score = 1.0

                match_type = "filter"

            elif normalise(phrase) == normalise(name):

                score = 1.0

                match_type = "exact_name"

            elif phrase in name:

                score = 0.95

                match_type = "name_phrase"

            elif phrase in text:

                score = 0.85

                match_type = "description_phrase"

            else:

                matched = (
                    tokens & tokenize(text)
                )

                coverage = (
                    len(matched) / len(tokens)
                    if tokens else 0.0
                )

                if coverage < 0.5:

                    continue

                score = 0.4 + 0.35 * coverage

                match_type = "keyword_overlap"

            evidence.append(
                self._evidence(
                    row,
                    "item",
                    score,
                    match_type,
                )
            )

        evidence.sort(
            key=lambda item: (
                -item.relevance,
                item.data.get("cost")
                if isinstance(
                    item.data.get("cost"),
                    (int, float),
                )
                else float("inf"),
                item.entity_id,
            )
        )

        return self._result(
            query,
            evidence[:limit],
            started,
            (
                "Item effects and prices are "
                "snapshot-derived and not "
                "verified against the current patch.",
            ),
        )

    def get_popular_items(
        self,
        hero: int | str,
        phase: str,
        maximum_cost: float | None = None,
        limit: int = 10,
    ) -> RetrievalResult:

        started = time.perf_counter()

        self._validate_limit(limit)

        if phase not in self.PHASES:

            raise ValueError(
                "Invalid build phase."
            )

        if maximum_cost is not None:

            if (
                type(maximum_cost) not in (int, float)
                or not math.isfinite(maximum_cost)
                or maximum_cost < 0
            ):

                raise ValueError(
                    "Invalid maximum item cost."
                )

        hero_id = self._require_hero_id(hero)

        conditions = [
            "p.hero_id = ?",
            "p.phase = ?",
            "i.shop_eligible = 1",
        ]

        parameters = [
            hero_id,
            phase,
        ]

        if maximum_cost is not None:

            conditions.append("i.cost <= ?")

            parameters.append(maximum_cost)

        where = " AND ".join(conditions)

        with self._connect() as connection:

            rows = connection.execute(
                f"""
                SELECT
                    p.item_id,
                    p.pick_pct,
                    p.winrate_pct,
                    p.statistics_timestamp,
                    i.name,
                    i.class_name,
                    i.raw_json
                FROM popular_items AS p
                JOIN items AS i
                    ON i.id = p.item_id
                WHERE {where}
                ORDER BY
                    p.pick_pct DESC,
                    p.item_id ASC
                LIMIT ?
                """,
                [*parameters, limit],
            ).fetchall()

        evidence = []

        for row in rows:

            evidence.append(
                KnowledgeEvidence(
                    evidence_id=(
                        f"popularity:{hero_id}:"
                        f"{phase}:{row['item_id']}"
                    ),
                    entity_type="popular_item",
                    entity_id=row["item_id"],
                    name=(
                        row["name"]
                        or row["class_name"]
                    ),
                    relevance=round(
                        row["pick_pct"] / 100,
                        4,
                    ),
                    match_type="hero_item_popularity",
                    data={
                        "hero_id": hero_id,
                        "phase": phase,
                        "pick_pct": row["pick_pct"],
                        "winrate_pct": row["winrate_pct"],
                        "statistics_timestamp": (
                            row["statistics_timestamp"]
                        ),
                        "item": json.loads(
                            row["raw_json"]
                        ),
                    },
                )
            )

        return self._result(
            f"{hero}: {phase}",
            evidence,
            started,
            (
                "Popularity is descriptive evidence, "
                "not proof of item effectiveness.",
                "Statistics are not verified against "
                "the current game patch.",
            ),
        )

    def get_hero_context(
        self,
        hero: int | str,
        include_popularity: bool = True,
        items_per_phase: int = 5,
    ) -> dict:

        started = time.perf_counter()

        hero_id = self._require_hero_id(hero)

        result = {
            "hero": self.resolve_hero(
                hero_id
            ).to_dict(),
            "abilities": self.get_abilities(
                hero_id
            ).to_dict(),
            "popular_items": {},
            "metadata": self.get_metadata(),
            "patch_verified": False,
        }

        if include_popularity:

            for phase in self.PHASES:

                result["popular_items"][phase] = (
                    self.get_popular_items(
                        hero_id,
                        phase,
                        limit=items_per_phase,
                    ).to_dict()
                )

        result["processing_ms"] = round(
            (
                time.perf_counter()
                - started
            ) * 1000,
            4,
        )

        return result

    def get_matchup_context(
        self,
        player_hero: int | str,
        opponent_hero: int | str,
    ) -> dict:

        started = time.perf_counter()

        player_id = self._require_hero_id(
            player_hero
        )

        opponent_id = self._require_hero_id(
            opponent_hero
        )

        return {
            "player": self.get_hero_context(
                player_id,
                include_popularity=True,
            ),
            "opponent": self.get_hero_context(
                opponent_id,
                include_popularity=False,
            ),
            "patch_verified": False,
            "warnings": [
                "This is retrieved hero evidence, "
                "not measured matchup performance.",
            ],
            "processing_ms": round(
                (
                    time.perf_counter()
                    - started
                ) * 1000,
                4,
            ),
        }
