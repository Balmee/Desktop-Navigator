
from __future__ import annotations

from copy import deepcopy

from PIL import Image

from aura.perception.compact_visual_evidence import (
    COMPACT_VISUAL_EVIDENCE_SCHEMA,
    validate_compact_evidence,
    VisualEvidenceValidationError,
)

from aura.perception.compact_vision_analyser import (
    CompactVisionAnalyser,
)


def make_evidence():

    return {
        "scene_type": "gameplay",
        "setting": "indoor",

        "entities": [
            {
                "type": "character",
                "name": "Abrams",
                "team": "unknown",
                "position": "right",
                "distance": "medium",
            }
        ],

        "geometry": [
            {
                "type": "stairs",
                "position": "right",
            }
        ],

        "combat_cues": [],

        "limitations": [
            "unclear_affiliation"
        ],
    }


def expect_rejection(
    evidence,
    description,
):

    try:

        validate_compact_evidence(
            evidence
        )

    except VisualEvidenceValidationError:

        print(f"PASS: {description}")

        return

    raise AssertionError(
        f"Invalid evidence accepted: {description}"
    )


def main():

    print(
        "\n========== COMPACT EVIDENCE TESTS ==========\n"
    )

    evidence = make_evidence()

    assert validate_compact_evidence(
        evidence
    ) == evidence

    print("PASS: Valid compact evidence")

    duplicate = deepcopy(evidence)

    duplicate["entities"] *= 3

    result = validate_compact_evidence(
        duplicate
    )

    assert len(result["entities"]) == 1

    assert len(duplicate["entities"]) == 3

    print("PASS: Entity duplicate suppression")

    duplicate = deepcopy(evidence)

    duplicate["geometry"] *= 3

    result = validate_compact_evidence(
        duplicate
    )

    assert len(result["geometry"]) == 1

    print("PASS: Geometry duplicate suppression")

    duplicate = deepcopy(evidence)

    duplicate["combat_cues"] = [
        "projectile",
        "projectile",
    ]

    result = validate_compact_evidence(
        duplicate
    )

    assert result["combat_cues"] == [
        "projectile"
    ]

    print("PASS: Combat cue deduplication")

    distinct = deepcopy(evidence)

    second = dict(
        distinct["entities"][0]
    )

    second["position"] = "left"

    distinct["entities"].append(
        second
    )

    result = validate_compact_evidence(
        distinct
    )

    assert len(result["entities"]) == 2

    print("PASS: Distinct observations preserved")

    invalid = deepcopy(evidence)

    invalid["health"] = 730

    expect_rejection(
        invalid,
        "Numerical HUD field rejection",
    )

    invalid = deepcopy(evidence)

    invalid["entities"][0]["description"] = (
        "An enemy preparing to attack."
    )

    expect_rejection(
        invalid,
        "Unsupported description rejection",
    )

    invalid = deepcopy(evidence)

    invalid["geometry"][0]["type"] = "rug"

    expect_rejection(
        invalid,
        "Unsupported geometry category",
    )

    invalid = deepcopy(evidence)

    invalid["entities"][0]["team"] = (
        "probably_hostile"
    )

    expect_rejection(
        invalid,
        "Invalid affiliation rejection",
    )

    invalid = deepcopy(evidence)

    invalid["interpretations"] = [
        "The player should retreat."
    ]

    expect_rejection(
        invalid,
        "Tactical interpretation rejection",
    )

    unknown = {
        "scene_type": "unknown",
        "setting": "unknown",
        "entities": [],
        "geometry": [],
        "combat_cues": [],
        "limitations": [
            "unclear_scene"
        ],
    }

    assert validate_compact_evidence(
        unknown
    ) == unknown

    print("PASS: Unknown scene representation")

    analyser = CompactVisionAnalyser()

    image = Image.new(
        "RGB",
        (1920, 1080),
    )

    encoded, metadata = (
        analyser._encode_image(image)
    )

    payload = analyser._build_payload(
        encoded
    )

    assert payload["format"] == (
        COMPACT_VISUAL_EVIDENCE_SCHEMA
    )

    assert analyser.schema_version == "2.0"

    assert payload["options"][
        "temperature"
    ] == 0.0

    assert analyser._validate_evidence(
        evidence
    ) == evidence

    print("PASS: Compact analyser integration")

    print(
        "\nAll 12 compact evidence tests passed."
    )


if __name__ == "__main__":

    main()
