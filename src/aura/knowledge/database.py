
from __future__ import annotations

import json
import sqlite3

from pathlib import Path
from typing import Any

from aura.knowledge.catalogue import (
    KnowledgeCatalogue,
    KnowledgeValidationError,
    normalise_name,
)


SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS heroes (
    id INTEGER PRIMARY KEY,
    class_name TEXT NOT NULL UNIQUE,
    name TEXT,
    normalised_name TEXT,
    hero_type TEXT,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    class_name TEXT NOT NULL UNIQUE,
    name TEXT,
    normalised_name TEXT,
    type TEXT,
    cost REAL,
    item_tier INTEGER,
    item_slot_type TEXT,
    shop_eligible INTEGER NOT NULL
        CHECK (shop_eligible IN (0, 1)),
    searchable_text TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ranks (
    tier INTEGER PRIMARY KEY,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hero_abilities (
    hero_id INTEGER NOT NULL,
    slot INTEGER NOT NULL
        CHECK (slot BETWEEN 1 AND 4),
    ability_id INTEGER NOT NULL,

    PRIMARY KEY (hero_id, slot),

    FOREIGN KEY (hero_id)
        REFERENCES heroes(id),

    FOREIGN KEY (ability_id)
        REFERENCES items(id)
);

CREATE TABLE IF NOT EXISTS popular_items (
    hero_id INTEGER NOT NULL,
    phase TEXT NOT NULL
        CHECK (
            phase IN (
                'early_game',
                'mid_game',
                'late_game'
            )
        ),
    item_id INTEGER NOT NULL,
    pick_pct REAL NOT NULL
        CHECK (pick_pct BETWEEN 0 AND 100),
    winrate_pct REAL NOT NULL
        CHECK (winrate_pct BETWEEN 0 AND 100),
    statistics_timestamp TEXT,

    PRIMARY KEY (hero_id, phase, item_id),

    FOREIGN KEY (hero_id)
        REFERENCES heroes(id),

    FOREIGN KEY (item_id)
        REFERENCES items(id)
);

CREATE INDEX IF NOT EXISTS idx_hero_name
    ON heroes(normalised_name);

CREATE INDEX IF NOT EXISTS idx_item_name
    ON items(normalised_name);

CREATE INDEX IF NOT EXISTS idx_item_type
    ON items(type);

CREATE INDEX IF NOT EXISTS idx_shop_cost
    ON items(shop_eligible, cost);

CREATE INDEX IF NOT EXISTS idx_shop_category
    ON items(
        shop_eligible,
        item_slot_type,
        cost
    );

CREATE INDEX IF NOT EXISTS idx_popularity
    ON popular_items(
        hero_id,
        phase,
        pick_pct DESC
    );

CREATE INDEX IF NOT EXISTS idx_ability_item
    ON hero_abilities(ability_id);

CREATE INDEX IF NOT EXISTS idx_popular_item
    ON popular_items(item_id);
"""


class KnowledgeDatabase:

    SCHEMA_VERSION = "1.0"

    TABLES = (
        "heroes",
        "items",
        "ranks",
        "hero_abilities",
        "popular_items",
        "metadata",
    )

    def __init__(
        self,
        path: Path | str = (
            "data/knowledge/deadlock.sqlite3"
        ),
    ) -> None:

        self.path = Path(path)

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.connection = sqlite3.connect(
            str(self.path),
            timeout=10.0,
        )

        self.connection.row_factory = sqlite3.Row

        try:

            self.connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            self.connection.execute(
                "PRAGMA journal_mode = WAL"
            )

            self.connection.execute(
                "PRAGMA synchronous = FULL"
            )

            self.connection.execute(
                "PRAGMA busy_timeout = 10000"
            )

            version = self.connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if version not in (0, 1):
                raise KnowledgeValidationError(
                    f"Unsupported database version: {version}"
                )

            self.connection.executescript(SCHEMA)

            self.connection.execute(
                "PRAGMA user_version = 1"
            )

            self.connection.commit()

        except Exception:

            self.connection.close()
            raise

    def __enter__(self):

        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):

        self.close()

    def close(self) -> None:

        self.connection.close()

    @staticmethod
    def _encode(value: Any) -> str:

        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    @staticmethod
    def _normalised(value: Any) -> str:

        if not isinstance(value, str):
            return ""

        return normalise_name(value)

    def import_catalogue(
        self,
        catalogue: KnowledgeCatalogue,
    ) -> dict:

        audit = catalogue.audit()

        if audit["unresolved_abilities"]:

            raise KnowledgeValidationError(
                "Catalogue contains unresolved abilities."
            )

        if audit["unresolved_popular_items"]:

            raise KnowledgeValidationError(
                "Catalogue contains unresolved popular items."
            )

        if audit["non_shop_popularity"]:

            raise KnowledgeValidationError(
                "Popularity data contains non-shop items."
            )

        heroes = []
        items = []
        ranks = []
        abilities = []
        popularity = []

        for hero in catalogue.heroes:

            heroes.append((
                hero["id"],
                hero["class_name"],
                hero.get("name"),
                self._normalised(hero.get("name")),
                hero.get("hero_type"),
                self._encode(hero),
            ))

            for entry in catalogue.get_hero_abilities(
                hero["id"]
            ):

                abilities.append((
                    hero["id"],
                    entry["slot"],
                    entry["ability"]["id"],
                ))

            for phase in catalogue.BUILD_PHASES:

                for entry in catalogue.get_popular_items(
                    hero["id"],
                    phase,
                ):

                    item = catalogue.get_item(
                        entry["class_name"]
                        or entry["item_id"]
                    )

                    popularity.append((
                        hero["id"],
                        phase,
                        item["id"],
                        entry["pick_pct"],
                        entry["winrate_pct"],
                        self._encode(
                            entry["statistics_timestamp"]
                        ),
                    ))

        for item in catalogue.items:

            eligible = catalogue.is_shop_item(item)

            cost = item.get("cost")

            if type(cost) not in (int, float):
                cost = None

            searchable = " ".join([
                str(item.get("name") or ""),
                str(item.get("class_name") or ""),
                str(item.get("description") or ""),
            ]).casefold()

            items.append((
                item["id"],
                item["class_name"],
                item.get("name"),
                self._normalised(item.get("name")),
                item.get("type"),
                cost,
                item.get("item_tier"),
                item.get("item_slot_type"),
                int(eligible),
                searchable,
                self._encode(item),
            ))

        for rank in catalogue.ranks:

            ranks.append((
                rank["tier"],
                self._encode(rank),
            ))

        metadata = {
            "database_schema_version": (
                self.SCHEMA_VERSION
            ),
            "catalogue_metadata": catalogue.metadata,
            "catalogue_audit": audit,
        }

        # All changes occur in one transaction.
        # A failed import restores the previous dataset.

        with self.connection:

            self.connection.execute(
                "BEGIN IMMEDIATE"
            )

            for table in (
                "popular_items",
                "hero_abilities",
                "heroes",
                "items",
                "ranks",
                "metadata",
            ):

                self.connection.execute(
                    f"DELETE FROM {table}"
                )

            self.connection.executemany(
                """
                INSERT INTO heroes VALUES (
                    ?, ?, ?, ?, ?, ?
                )
                """,
                heroes,
            )

            self.connection.executemany(
                """
                INSERT INTO items VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                items,
            )

            self.connection.executemany(
                """
                INSERT INTO ranks VALUES (?, ?)
                """,
                ranks,
            )

            self.connection.executemany(
                """
                INSERT INTO hero_abilities
                VALUES (?, ?, ?)
                """,
                abilities,
            )

            self.connection.executemany(
                """
                INSERT INTO popular_items
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                popularity,
            )

            self.connection.executemany(
                """
                INSERT INTO metadata
                VALUES (?, ?)
                """,
                [
                    (key, self._encode(value))
                    for key, value in metadata.items()
                ],
            )

            violations = self.connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:

                raise KnowledgeValidationError(
                    "Foreign key validation failed."
                )

        return self.get_summary()

    def get_metadata(self) -> dict:

        rows = self.connection.execute(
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
    ) -> dict | None:

        if table not in ("heroes", "items"):

            raise ValueError(
                "Unsupported lookup table."
            )

        if type(identifier) is int:

            row = self.connection.execute(
                f"""
                SELECT raw_json FROM {table}
                WHERE id = ?
                """,
                (identifier,),
            ).fetchone()

            return (
                json.loads(row["raw_json"])
                if row else None
            )

        if not isinstance(identifier, str):

            raise TypeError(
                "Identifier must be an integer or string."
            )

        identifier = identifier.strip()

        row = self.connection.execute(
            f"""
            SELECT raw_json FROM {table}
            WHERE class_name = ?
            """,
            (identifier,),
        ).fetchone()

        if row:

            return json.loads(row["raw_json"])

        if identifier.isdigit():

            result = self._resolve(
                table,
                int(identifier),
            )

            if result is not None:
                return result

        rows = self.connection.execute(
            f"""
            SELECT raw_json FROM {table}
            WHERE normalised_name = ?
            LIMIT 2
            """,
            (normalise_name(identifier),),
        ).fetchall()

        if len(rows) > 1:

            raise KnowledgeValidationError(
                f"Ambiguous name: {identifier}"
            )

        return (
            json.loads(rows[0]["raw_json"])
            if rows else None
        )

    def get_hero(
        self,
        identifier: int | str,
    ) -> dict | None:

        return self._resolve(
            "heroes",
            identifier,
        )

    def get_item(
        self,
        identifier: int | str,
    ) -> dict | None:

        return self._resolve(
            "items",
            identifier,
        )

    def get_rank(
        self,
        tier: int,
    ) -> dict | None:

        row = self.connection.execute(
            """
            SELECT raw_json FROM ranks
            WHERE tier = ?
            """,
            (tier,),
        ).fetchone()

        return (
            json.loads(row["raw_json"])
            if row else None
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

        rows = self.connection.execute(
            """
            SELECT
                ha.slot,
                i.class_name,
                i.raw_json
            FROM hero_abilities AS ha
            JOIN items AS i
                ON ha.ability_id = i.id
            WHERE ha.hero_id = ?
            ORDER BY ha.slot
            """,
            (hero["id"],),
        ).fetchall()

        return [
            {
                "slot": row["slot"],
                "class_name": row["class_name"],
                "resolved": True,
                "ability": json.loads(
                    row["raw_json"]
                ),
            }
            for row in rows
        ]

    def get_popular_items(
        self,
        identifier: int | str,
        phase: str,
    ) -> list[dict]:

        if phase not in KnowledgeCatalogue.BUILD_PHASES:

            raise ValueError(
                f"Invalid build phase: {phase}"
            )

        hero = self._require_hero(identifier)

        rows = self.connection.execute(
            """
            SELECT
                p.item_id,
                p.pick_pct,
                p.winrate_pct,
                p.statistics_timestamp,
                i.class_name,
                i.name,
                i.cost,
                i.item_tier,
                i.item_slot_type,
                i.shop_eligible
            FROM popular_items AS p
            JOIN items AS i
                ON p.item_id = i.id
            WHERE p.hero_id = ?
                AND p.phase = ?
            ORDER BY p.pick_pct DESC, p.rowid
            """,
            (hero["id"], phase),
        ).fetchall()

        return [
            {
                "item_id": row["item_id"],
                "class_name": row["class_name"],
                "name": row["name"],
                "cost": row["cost"],
                "item_tier": row["item_tier"],
                "item_slot_type": row["item_slot_type"],
                "pick_pct": row["pick_pct"],
                "winrate_pct": row["winrate_pct"],
                "statistics_timestamp": json.loads(
                    row["statistics_timestamp"]
                ),
                "resolved": True,
                "shop_eligible": bool(
                    row["shop_eligible"]
                ),
            }
            for row in rows
        ]

    def search_shop_items(
        self,
        query: str = "",
        maximum_cost: int | None = None,
        category: str | None = None,
        tier: int | None = None,
        limit: int = 20,
    ) -> list[dict]:

        if type(limit) is not int or limit < 1:

            raise ValueError(
                "Limit must be a positive integer."
            )

        if maximum_cost is not None and maximum_cost < 0:

            raise ValueError(
                "Maximum cost cannot be negative."
            )

        conditions = ["shop_eligible = 1"]
        parameters = []

        query = query.casefold().strip()

        if query:

            conditions.append(
                "instr(searchable_text, ?) > 0"
            )

            parameters.append(query)

        if maximum_cost is not None:

            conditions.append("cost <= ?")
            parameters.append(maximum_cost)

        if category is not None:

            conditions.append("item_slot_type = ?")
            parameters.append(category.casefold())

        if tier is not None:

            conditions.append("item_tier = ?")
            parameters.append(tier)

        parameters.append(limit)

        where_clause = " AND ".join(conditions)

        rows = self.connection.execute(
            f"""
            SELECT raw_json FROM items
            WHERE {where_clause}
            ORDER BY
                cost,
                COALESCE(name, ''),
                rowid
            LIMIT ?
            """,
            parameters,
        ).fetchall()

        return [
            json.loads(row["raw_json"])
            for row in rows
        ]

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
                for phase in KnowledgeCatalogue.BUILD_PHASES
            },
            "knowledge_metadata": self.get_metadata().get(
                "catalogue_metadata",
                {},
            ),
        }

    def get_summary(self) -> dict:

        counts = {}

        for table in self.TABLES:

            counts[table] = self.connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

        counts["abilities"] = self.connection.execute(
            """
            SELECT COUNT(*) FROM items
            WHERE type = 'ability'
            """
        ).fetchone()[0]

        counts["shop_items"] = self.connection.execute(
            """
            SELECT COUNT(*) FROM items
            WHERE shop_eligible = 1
            """
        ).fetchone()[0]

        return counts

    def verify_integrity(self) -> dict:

        integrity = [
            row[0]
            for row in self.connection.execute(
                "PRAGMA integrity_check"
            ).fetchall()
        ]

        violations = [
            tuple(row)
            for row in self.connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()
        ]

        return {
            "integrity_check": integrity,
            "foreign_key_violations": violations,
            "passed": (
                integrity == ["ok"]
                and not violations
            ),
        }
