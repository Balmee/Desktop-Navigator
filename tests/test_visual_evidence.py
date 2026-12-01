
from __future__ import annotations

import json

from copy import deepcopy

from aura.perception.visual_evidence import (
    validate_visual_evidence,
    VisualEvidenceValidationError,
    VISUAL_EVIDENCE_SCHEMA,
)

from aura.perception.ollama_vision_analyser import (
    OllamaVisionAnalyser,
    OllamaVisionConfig,
)

from PIL import Image


def make_evidence():

    return {
        "scene_type": "gameplay",

        "scene_summary": (
            "Third-person character in an urban lane."
        ),

        "visible_entities": [
            {
                "entity_type": "character",
                "affiliation": "unknown",
                "screen_position": "centre",
                "apparent_distance": "medium",
                "description": "Visible character.",
                "confidence": "medium",
            }
        ],

        "environment": {
            "setting": "Urban street",
            "cover": ["Stone wall"],
            "obstacles": [],
            "visible_paths": ["Street ahead"],
        },

        "combat": {
            "activity": "unknown",
            "observations": [],
        },

        "interpretations": [],

        "uncertainties": [
            "Affiliation is unclear."
        ],
    }


def expect_rejection(
    evidence,
    description,
):

    try:

        validate_visual_evidence(
            evidence
        )

    except VisualEvidenceValidationError:

        print(
            f"PASS: {description}"
        )

        return

    raise AssertionError(
        f"Invalid evidence accepted: {description}"
    )


def main():

    print(
        "\n========== VISUAL EVIDENCE TESTS ==========\n"
    )

    evidence = make_evidence()

    assert validate_visual_evidence(
        evidence
    ) == evidence

    print("PASS: Valid visual evidence")

    invalid = deepcopy(evidence)

    del invalid["scene_type"]

    expect_rejection(
        invalid,
        "Missing required field",
    )

    invalid = deepcopy(evidence)

    invalid["health"] = 80

    expect_rejection(
        invalid,
        "Unexpected numerical HUD field",
    )

    invalid = deepcopy(evidence)

    invalid["scene_type"] = "invented_scene"

    expect_rejection(
        invalid,
        "Invalid scene classification",
    )

    invalid = deepcopy(evidence)

    invalid["visible_entities"][0][
        "confidence"
    ] = 0.95

    expect_rejection(
        invalid,
        "Invalid confidence type",
    )

    invalid = deepcopy(evidence)

    invalid["visible_entities"][0][
        "affiliation"
    ] = "probably_enemy"

    expect_rejection(
        invalid,
        "Invalid entity affiliation",
    )

    invalid = deepcopy(evidence)

    invalid["visible_entities"][0][
        "description"
    ] = "   "

    expect_rejection(
        invalid,
        "Empty entity description",
    )

    invalid = deepcopy(evidence)

    invalid["visible_entities"] *= 11

    expect_rejection(
        invalid,
        "Entity count limit",
    )

    invalid = deepcopy(evidence)

    invalid["environment"]["cover"] = (
        "Stone wall"
    )

    expect_rejection(
        invalid,
        "Invalid environment field type",
    )

    invalid = deepcopy(evidence)

    invalid["interpretations"] = [
        {
            "claim": "Possible engagement",
            "confidence": "low",
        }
    ]

    expect_rejection(
        invalid,
        "Interpretation without supporting evidence",
    )

    invalid = deepcopy(evidence)

    invalid["scene_summary"] = "x" * 401

    expect_rejection(
        invalid,
        "Description length limit",
    )

    minimal = make_evidence()

    minimal["scene_type"] = "unknown"

    minimal["visible_entities"] = []

    minimal["environment"] = {
        "setting": "Unknown",
        "cover": [],
        "obstacles": [],
        "visible_paths": [],
    }

    assert validate_visual_evidence(
        minimal
    )

    print("PASS: Uncertain scene representation")

    json.dumps(
        VISUAL_EVIDENCE_SCHEMA,
        allow_nan=False,
    )

    print("PASS: JSON schema serialisation")

    analyser = OllamaVisionAnalyser()

    image = Image.new(
        "RGB",
        (1920, 1080),
        (50, 80, 120),
    )

    encoded, metadata = (
        analyser._encode_image(image)
    )

    assert metadata["original_size"] == [
        1920, 1080
    ]

    assert metadata["inference_size"] == [
        1280, 720
    ]

    assert encoded

    assert image.size == (1920, 1080)

    print("PASS: Image resizing and encoding")

    payload = analyser._build_payload(
        encoded
    )

    assert payload["stream"] is False

    assert payload["format"] == (
        VISUAL_EVIDENCE_SCHEMA
    )

    assert payload["messages"][1][
        "images"
    ] == [encoded]

    print("PASS: Structured Ollama request")

    try:

        OllamaVisionConfig(
            host="https://example.com"
        )

    except ValueError:

        print("PASS: Non-local endpoint rejection")

    else:

        raise AssertionError(
            "Remote endpoint was accepted."
        )

    print(
        "\nAll 16 visual evidence tests passed."
    )


if __name__ == "__main__":

    main()
