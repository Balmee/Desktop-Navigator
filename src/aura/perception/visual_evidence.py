
from __future__ import annotations

from typing import Any


SCHEMA_VERSION = "1.0"


def enum(*values):

    return {
        "type": "string",
        "enum": list(values),
    }


def text(max_length=300):

    return {
        "type": "string",
        "minLength": 1,
        "maxLength": max_length,
    }


def array(items, max_items=8):

    return {
        "type": "array",
        "items": items,
        "maxItems": max_items,
    }


def obj(properties):

    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


CONFIDENCE = enum(
    "low",
    "medium",
    "high",
)


VISUAL_EVIDENCE_SCHEMA = obj({

    "scene_type": enum(
        "gameplay",
        "menu",
        "loading",
        "spectating",
        "unknown",
    ),

    "scene_summary": text(400),

    "visible_entities": array(

        obj({

            "entity_type": enum(
                "character",
                "npc",
                "structure",
                "projectile",
                "effect",
                "unknown",
            ),

            "affiliation": enum(
                "self",
                "friendly",
                "hostile",
                "neutral",
                "unknown",
            ),

            "screen_position": enum(
                "left",
                "centre_left",
                "centre",
                "centre_right",
                "right",
                "unknown",
            ),

            "apparent_distance": enum(
                "near",
                "medium",
                "far",
                "unknown",
            ),

            "description": text(),

            "confidence": CONFIDENCE,

        }),

        max_items=10,

    ),

    "environment": obj({

        "setting": text(),

        "cover": array(text()),

        "obstacles": array(text()),

        "visible_paths": array(text()),

    }),

    "combat": obj({

        "activity": enum(
            "visible",
            "possible",
            "not_observed",
            "unknown",
        ),

        "observations": array(text()),

    }),

    "interpretations": array(

        obj({

            "claim": text(),

            "supporting_evidence": text(),

            "confidence": CONFIDENCE,

        }),

        max_items=5,

    ),

    "uncertainties": array(
        text(),
        max_items=8,
    ),

})


class VisualEvidenceValidationError(ValueError):

    pass


def validate_value(
    value: Any,
    schema: dict,
    path: str = "$",
) -> None:

    expected_type = schema["type"]

    if expected_type == "object":

        if not isinstance(value, dict):

            raise VisualEvidenceValidationError(
                f"{path}: expected object."
            )

        properties = schema["properties"]

        required = set(
            schema.get("required", [])
        )

        missing = required - set(value)

        if missing:

            raise VisualEvidenceValidationError(
                f"{path}: missing fields "
                f"{sorted(missing)}."
            )

        if not schema.get(
            "additionalProperties", True
        ):

            unexpected = (
                set(value) - set(properties)
            )

            if unexpected:

                raise VisualEvidenceValidationError(
                    f"{path}: unexpected fields "
                    f"{sorted(unexpected)}."
                )

        for key, item in value.items():

            if key in properties:

                validate_value(
                    item,
                    properties[key],
                    f"{path}.{key}",
                )

    elif expected_type == "array":

        if not isinstance(value, list):

            raise VisualEvidenceValidationError(
                f"{path}: expected array."
            )

        if len(value) > schema.get(
            "maxItems", float("inf")
        ):

            raise VisualEvidenceValidationError(
                f"{path}: too many items."
            )

        for index, item in enumerate(value):

            validate_value(
                item,
                schema["items"],
                f"{path}[{index}]",
            )

    elif expected_type == "string":

        if not isinstance(value, str):

            raise VisualEvidenceValidationError(
                f"{path}: expected string."
            )

        if not value.strip():

            raise VisualEvidenceValidationError(
                f"{path}: empty string."
            )

        if len(value) > schema.get(
            "maxLength", float("inf")
        ):

            raise VisualEvidenceValidationError(
                f"{path}: string too long."
            )

        if len(value) < schema.get(
            "minLength", 0
        ):

            raise VisualEvidenceValidationError(
                f"{path}: string too short."
            )

        allowed = schema.get("enum")

        if allowed is not None:

            if value not in allowed:

                raise VisualEvidenceValidationError(
                    f"{path}: invalid value "
                    f"{value!r}."
                )

    else:

        raise VisualEvidenceValidationError(
            f"{path}: unsupported schema type."
        )


def validate_visual_evidence(
    evidence: dict,
) -> dict:

    validate_value(
        evidence,
        VISUAL_EVIDENCE_SCHEMA,
    )

    return evidence
