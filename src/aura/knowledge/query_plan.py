
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum


class QueryIntent(str, Enum):

    HERO_INFORMATION = "hero_information"
    ABILITY_INFORMATION = "ability_information"
    ITEM_INFORMATION = "item_information"
    BUILD_RECOMMENDATION = "build_recommendation"
    COUNTER_BUILD = "counter_build"
    MATCHUP_STRATEGY = "matchup_strategy"
    BUDGET_RECOMMENDATION = "budget_recommendation"
    COMBAT_STRATEGY = "combat_strategy"
    GENERAL_GAMEPLAY = "general_gameplay"
    UNKNOWN = "unknown"


class GamePhase(str, Enum):

    EARLY = "early_game"
    MID = "mid_game"
    LATE = "late_game"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class QueryPlan:

    intents: tuple[QueryIntent, ...]

    player_hero: str | None = None

    opponent_heroes: tuple[str, ...] = ()

    referenced_heroes: tuple[str, ...] = ()

    referenced_items: tuple[str, ...] = ()

    referenced_abilities: tuple[str, ...] = ()

    owned_items: tuple[str, ...] = ()

    budget: int | None = None

    phase: GamePhase = GamePhase.UNKNOWN

    gameplay_problem: str | None = None

    desired_effects: tuple[str, ...] = ()

    search_terms: tuple[str, ...] = ()

    clarification_needed: bool = False

    clarification_question: str | None = None

    def to_dict(self) -> dict:

        return asdict(self)


def query_plan_schema() -> dict:

    nullable_string = {
        "type": ["string", "null"]
    }

    def string_array(maximum=6):

        return {
            "type": "array",
            "maxItems": maximum,
            "items": {
                "type": "string",
                "minLength": 1,
                "maxLength": 160,
            },
        }

    properties = {
        "intents": {
            "type": "array",
            "minItems": 1,
            "maxItems": 5,
            "items": {
                "type": "string",
                "enum": [
                    intent.value
                    for intent in QueryIntent
                ],
            },
        },
        "player_hero": nullable_string,
        "opponent_heroes": string_array(),
        "referenced_heroes": string_array(),
        "referenced_items": string_array(),
        "referenced_abilities": string_array(),
        "owned_items": string_array(12),
        "budget": {
            "type": ["integer", "null"],
            "minimum": 0,
            "maximum": 1000000,
        },
        "phase": {
            "type": "string",
            "enum": [
                phase.value
                for phase in GamePhase
            ],
        },
        "gameplay_problem": nullable_string,
        "desired_effects": string_array(),
        "search_terms": string_array(),
        "clarification_needed": {
            "type": "boolean"
        },
        "clarification_question": nullable_string,
    }

    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def validate_query_plan(data: dict) -> QueryPlan:

    if not isinstance(data, dict):

        raise ValueError(
            "Query plan must be an object."
        )

    expected = set(
        query_plan_schema()["properties"]
    )

    if set(data) != expected:

        raise ValueError(
            "Missing or unexpected plan fields."
        )

    def optional_text(key, maximum=500):

        value = data[key]

        if value is None:

            return None

        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > maximum
        ):

            raise ValueError(
                f"Invalid text field: {key}"
            )

        return value.strip()

    def text_array(key, maximum=6):

        values = data[key]

        if (
            not isinstance(values, list)
            or len(values) > maximum
        ):

            raise ValueError(
                f"Invalid array: {key}"
            )

        result = []

        seen = set()

        for value in values:

            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > 160
            ):

                raise ValueError(
                    f"Invalid array value: {key}"
                )

            value = value.strip()

            if value.casefold() not in seen:

                seen.add(value.casefold())

                result.append(value)

        return tuple(result)

    intents = tuple(
        QueryIntent(value)
        for value in text_array("intents", 5)
    )

    if not intents:

        raise ValueError(
            "At least one intent is required."
        )

    if (
        QueryIntent.UNKNOWN in intents
        and len(intents) > 1
    ):

        raise ValueError(
            "Unknown intent cannot be combined "
            "with known intents."
        )

    budget = data["budget"]

    if budget is not None:

        if (
            type(budget) is not int
            or not 0 <= budget <= 1000000
        ):

            raise ValueError("Invalid budget.")

    clarification = data["clarification_needed"]

    if type(clarification) is not bool:

        raise ValueError(
            "Invalid clarification flag."
        )

    question = optional_text(
        "clarification_question"
    )

    if clarification != (question is not None):

        raise ValueError(
            "Inconsistent clarification fields."
        )

    return QueryPlan(
        intents=intents,
        player_hero=optional_text(
            "player_hero", 160
        ),
        opponent_heroes=text_array(
            "opponent_heroes"
        ),
        referenced_heroes=text_array(
            "referenced_heroes"
        ),
        referenced_items=text_array(
            "referenced_items"
        ),
        referenced_abilities=text_array(
            "referenced_abilities"
        ),
        owned_items=text_array(
            "owned_items", 12
        ),
        budget=budget,
        phase=GamePhase(data["phase"]),
        gameplay_problem=optional_text(
            "gameplay_problem"
        ),
        desired_effects=text_array(
            "desired_effects"
        ),
        search_terms=text_array(
            "search_terms"
        ),
        clarification_needed=clarification,
        clarification_question=question,
    )
