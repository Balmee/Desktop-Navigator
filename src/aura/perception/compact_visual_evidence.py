from __future__ import annotations

from aura.perception.visual_evidence import (
    enum,
    text,
    array,
    obj,
    validate_value,
    VisualEvidenceValidationError,
)


SCHEMA_VERSION = "2.0"


COMPACT_VISUAL_EVIDENCE_SCHEMA = obj({

    "scene_type": enum(
        "gameplay",
        "menu",
        "loading",
        "spectating",
        "unknown",
    ),

    "setting": enum(
        "indoor",
        "outdoor",
        "mixed",
        "unknown",
    ),

    "entities": array(

        obj({

            "type": enum(
                "character",
                "npc",
                "structure",
                "unknown",
            ),

            "name": text(32),

            "team": enum(
                "self",
                "friendly",
                "hostile",
                "neutral",
                "unknown",
            ),

            "position": enum(
                "left",
                "centre",
                "right",
                "unknown",
            ),

            "distance": enum(
                "near",
                "medium",
                "far",
                "unknown",
            ),

        }),

        max_items=6,

    ),

    "geometry": array(

        obj({

            "type": enum(
                "wall",
                "pillar",
                "stairs",
                "doorway",
                "crate",
                "barrier",
                "open_space",
                "other",
            ),

            "position": enum(
                "left",
                "centre",
                "right",
                "unknown",
            ),

        }),

        max_items=5,

    ),

    "combat_cues": array(

        enum(
            "muzzle_flash",
            "projectile",
            "explosion",
            "damage_effect",
            "ability_effect",
            "unknown_effect",
        ),

        max_items=4,

    ),

    "limitations": array(

        enum(
            "unclear_affiliation",
            "occlusion",
            "unclear_identity",
            "unclear_scene",
            "limited_visibility",
            "unclear_effect",
        ),

        max_items=4,

    ),

})


def validate_compact_evidence(
    evidence: dict,
) -> dict:

    validate_value(
        evidence,
        COMPACT_VISUAL_EVIDENCE_SCHEMA,
    )

    # Remove exact duplicate observations.
    # Do not merge different entities based only
    # on their character name or screen position.

    cleaned = dict(evidence)

    for field in ("entities", "geometry"):

        unique = []
        seen = set()

        for item in evidence[field]:

            key = tuple(sorted(item.items()))

            if key not in seen:

                seen.add(key)
                unique.append(dict(item))

        cleaned[field] = unique

    for field in (
        "combat_cues",
        "limitations",
    ):

        cleaned[field] = list(
            dict.fromkeys(evidence[field])
        )

    return cleaned