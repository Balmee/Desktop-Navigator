
from __future__ import annotations

import argparse
import json
import time

from datetime import datetime
from pathlib import Path
from statistics import mean

from aura.knowledge.query_plan import (
    QueryIntent,
    GamePhase,
    validate_query_plan,
)

from aura.knowledge.query_planner import (
    QueryPlanner,
    QueryPlannerConfig,
)

from aura.knowledge.query_executor import (
    QueryExecutor,
)

from aura.knowledge.retrieval import (
    KnowledgeRetriever,
)


def make_plan(**changes):

    data = {
        "intents": ["general_gameplay"],
        "player_hero": None,
        "opponent_heroes": [],
        "referenced_heroes": [],
        "referenced_items": [],
        "referenced_abilities": [],
        "owned_items": [],
        "budget": None,
        "phase": "unknown",
        "gameplay_problem": None,
        "desired_effects": [],
        "search_terms": [],
        "clarification_needed": False,
        "clarification_question": None,
    }

    data.update(changes)

    return data


class FakeClient:

    def __init__(
        self,
        content="",
        done_reason="stop",
        error=None,
    ):

        self.content = content

        self.done_reason = done_reason

        self.error = error

        self.calls = []

    def chat(self, **kwargs):

        self.calls.append(kwargs)

        if self.error:

            raise self.error

        return {
            "message": {
                "content": self.content
            },
            "done_reason": self.done_reason,
        }


def expect_error(callback):

    try:

        callback()

    except (ValueError, TypeError):

        return

    raise AssertionError(
        "Expected validation error."
    )


def run_synthetic_tests():

    print(
        "\n========== QUERY PLANNER TESTS ==========\n"
    )

    passed = []

    def record(name):

        passed.append(name)

        print(f"PASS: {name}")

    plan = validate_query_plan(make_plan())

    assert plan.intents == (
        QueryIntent.GENERAL_GAMEPLAY,
    )

    record("Basic plan validation")

    plan = validate_query_plan(
        make_plan(
            intents=[
                "counter_build",
                "budget_recommendation",
            ],
            player_hero="Infernus",
            opponent_heroes=["Abrams"],
            budget=1600,
        )
    )

    assert plan.player_hero == "Infernus"

    assert plan.opponent_heroes == ("Abrams",)

    assert plan.budget == 1600

    record("Multi-intent query")

    assert plan.phase == GamePhase.UNKNOWN

    record("Unknown phase preserved")

    assert validate_query_plan(
        make_plan(budget=0)
    ).budget == 0

    record("Zero budget accepted")

    for invalid in (-1, True, 12.5, "1600"):

        expect_error(
            lambda: validate_query_plan(
                make_plan(budget=invalid)
            )
        )

    record("Invalid budgets rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(intents=["execute_sql"])
        )
    )

    record("Unsupported intent rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(intents=[])
        )
    )

    record("Empty intent rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(
                intents=[
                    "unknown",
                    "counter_build",
                ]
            )
        )
    )

    record("Conflicting intent rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(phase="invalid")
        )
    )

    record("Invalid phase rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(opponent_heroes="Abrams")
        )
    )

    record("Invalid array rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(
                opponent_heroes=["Abrams"] * 7
            )
        )
    )

    record("Oversized array rejected")

    plan = validate_query_plan(
        make_plan(
            opponent_heroes=[
                "Abrams",
                "abrams",
            ]
        )
    )

    assert plan.opponent_heroes == ("Abrams",)

    record("Duplicate entities removed")

    expect_error(
        lambda: validate_query_plan(
            make_plan(player_hero="")
        )
    )

    record("Empty hero rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(extra_field="unexpected")
        )
    )

    record("Unexpected field rejected")

    incomplete = make_plan()

    del incomplete["budget"]

    expect_error(
        lambda: validate_query_plan(incomplete)
    )

    record("Missing field rejected")

    expect_error(
        lambda: validate_query_plan(
            make_plan(clarification_needed=True)
        )
    )

    record("Inconsistent clarification rejected")

    plan = validate_query_plan(
        make_plan(
            clarification_needed=True,
            clarification_question=(
                "Which hero do you mean?"
            ),
        )
    )

    assert plan.clarification_needed

    record("Clarification accepted")

    fake = FakeClient(
        content=json.dumps(make_plan())
    )

    planner = QueryPlanner(client=fake)

    result = planner.plan(
        "How can I improve my farming?"
    )

    assert result.success

    assert result.plan is not None

    assert fake.calls[0]["format"]["type"] == (
        "object"
    )

    record("Structured model response")

    result = QueryPlanner(
        client=FakeClient("not json")
    ).plan("What should I build?")

    assert not result.success

    record("Malformed JSON rejected")

    result = QueryPlanner(
        client=FakeClient("")
    ).plan("What should I build?")

    assert not result.success

    record("Empty response rejected")

    result = QueryPlanner(
        client=FakeClient(
            content=json.dumps(make_plan()),
            done_reason="length",
        )
    ).plan("What should I build?")

    assert not result.success

    record("Truncated response rejected")

    result = QueryPlanner(
        client=FakeClient(
            error=TimeoutError("Timeout")
        )
    ).plan("What should I build?")

    assert not result.success

    record("Inference failure handled")

    result = planner.plan("")

    assert not result.success

    record("Empty question rejected")

    result = planner.plan("x" * 4001)

    assert not result.success

    record("Oversized question rejected")

    expect_error(
        lambda: QueryPlanner(
            QueryPlannerConfig(
                host="https://example.com"
            ),
            client=fake,
        )
    )

    record("Remote host rejected")

    result = planner.plan(
        "What should I buy?",
        gameplay_context={
            "player_hero": "Infernus"
        },
    )

    payload = json.loads(
        fake.calls[-1]["messages"][1]["content"]
    )

    assert payload["gameplay_context"][
        "player_hero"
    ] == "Infernus"

    record("Gameplay context forwarded")

    json.dumps(result.to_dict(), allow_nan=False)

    record("JSON serialisation")

    print(
        f"\nAll {len(passed)} "
        "query planner tests passed."
    )


def run_executor_tests(database_path):

    print(
        "\n========== EXECUTOR TESTS ==========\n"
    )

    executor = QueryExecutor(
        KnowledgeRetriever(database_path)
    )

    plan = validate_query_plan(
        make_plan(
            intents=["hero_information"],
            referenced_heroes=["Infernus"],
        )
    )

    result = executor.execute(plan)

    assert "Infernus" in (
        result.resolved_entities[
            "referenced_heroes"
        ]
    )

    assert any(
        item.entity_type == "ability"
        for item in result.evidence
    )

    print("PASS: Hero and ability retrieval")

    plan = validate_query_plan(
        make_plan(
            intents=["counter_build"],
            player_hero="Infernus",
            opponent_heroes=["Abrams"],
            budget=1600,
            search_terms=["healing reduction"],
        )
    )

    result = executor.execute(plan)

    assert result.resolved_entities[
        "player_hero"
    ] == "Infernus"

    assert "Abrams" in result.resolved_entities[
        "opponent_heroes"
    ]

    print("PASS: Matchup retrieval")

    candidates = [
        item
        for item in result.evidence
        if item.entity_type in {
            "item",
            "popular_item",
        }
    ]

    assert candidates

    for item in candidates:

        data = (
            item.data["item"]
            if item.entity_type == "popular_item"
            else item.data
        )

        assert data["cost"] <= 1600

    print("PASS: Candidate budget respected")

    identifiers = [
        item.evidence_id
        for item in result.evidence
    ]

    assert len(identifiers) == len(set(identifiers))

    print("PASS: Evidence deduplication")

    plan = validate_query_plan(
        make_plan(
            player_hero="Inferuns"
        )
    )

    result = executor.execute(plan)

    assert result.resolved_entities[
        "player_hero"
    ] is None

    assert result.unresolved_entities

    print("PASS: Fuzzy identity not assumed")

    plan = validate_query_plan(
        make_plan(
            clarification_needed=True,
            clarification_question=(
                "Which hero?"
            ),
        )
    )

    assert not executor.execute(plan).evidence

    print("PASS: Clarification prevents retrieval")

    plan = validate_query_plan(
        make_plan(
            intents=["build_recommendation"],
            player_hero="Infernus",
            owned_items=["Extended Magazine"],
            search_terms=["Extended Magazine"],
        )
    )

    result = executor.execute(plan)

    assert not any(
        item.entity_type == "popular_item"
        and item.name == "Extended Magazine"
        for item in result.evidence
    )

    print("PASS: Owned item excluded from popularity")

    plan = validate_query_plan(
        make_plan(
            intents=["ability_information"],
            referenced_abilities=["Afterburn"],
        )
    )

    result = executor.execute(plan)

    assert "Afterburn" in result.resolved_entities[
        "referenced_abilities"
    ]

    print("PASS: Independent ability lookup")

    print("\nAll 8 executor tests passed.")


LIVE_CASES = [
    {
        "name": "hero_information",
        "question": "What does Infernus do?",
        "intents": ["hero_information"],
        "heroes": ["Infernus"],
    },
    {
        "name": "ability_information",
        "question": "How does Afterburn work?",
        "intents": ["ability_information"],
        "abilities": ["Afterburn"],
    },
    {
        "name": "item_information",
        "question": "What does Extended Magazine do?",
        "intents": ["item_information"],
        "items": ["Extended Magazine"],
    },
    {
        "name": "counter_build",
        "question": (
            "I'm playing Infernus against Abrams. "
            "He keeps healing through my damage "
            "and I've only got 1,600 souls. "
            "What should I buy?"
        ),
        "intents": ["counter_build"],
        "player_hero": "Infernus",
        "opponents": ["Abrams"],
        "budget": 1600,
        "phase": "unknown",
    },
    {
        "name": "early_build",
        "question": (
            "What should I build on Infernus "
            "during the early game?"
        ),
        "intents": ["build_recommendation"],
        "heroes": ["Infernus"],
        "phase": "early_game",
    },
    {
        "name": "multiple_opponents",
        "question": (
            "I'm playing Abrams and struggling "
            "against Infernus and Seven. "
            "How should I fight them?"
        ),
        "intents": ["matchup_strategy"],
        "player_hero": "Abrams",
        "opponents": ["Infernus", "Seven"],
    },
    {
        "name": "budget",
        "question": (
            "I've got 800 souls to spend. "
            "What can I buy?"
        ),
        "intents": ["budget_recommendation"],
        "budget": 800,
    },
    {
        "name": "net_worth_not_budget",
        "question": (
            "I have 12000 total net worth, "
            "but I don't know my available souls. "
            "What should I build on Infernus?"
        ),
        "intents": ["build_recommendation"],
        "budget": None,
    },
    {
        "name": "owned_items",
        "question": (
            "I'm Infernus and already own "
            "Extended Magazine. "
            "What should I buy next?"
        ),
        "intents": ["build_recommendation"],
        "player_hero": "Infernus",
        "owned_items": ["Extended Magazine"],
    },
    {
        "name": "combat",
        "question": (
            "I'm low on health and two enemies "
            "are pushing me. Should I fight "
            "or back off?"
        ),
        "intents": ["combat_strategy"],
        "budget": None,
    },
    {
        "name": "general_gameplay",
        "question": (
            "How can I improve my farming?"
        ),
        "intents": ["general_gameplay"],
    },
    {
        "name": "contextual_question",
        "question": (
            "What should I buy to survive "
            "against my lane opponent?"
        ),
        "context": {
            "player_hero": "Infernus",
            "opponent_heroes": ["Abrams"],
            "available_souls": 1600,
        },
        "player_hero": "Infernus",
        "opponents": ["Abrams"],
        "budget": 1600,
    },
]


def evaluate_case(case, plan):

    checks = {}

    if "intents" in case:

        checks["intent"] = set(
            case["intents"]
        ).issubset({
            intent.value
            for intent in plan.intents
        })

    if "player_hero" in case:

        checks["player_hero"] = (
            (plan.player_hero or "").casefold()
            == case["player_hero"].casefold()
        )

    if "heroes" in case:

        heroes = {
            value.casefold()
            for value in plan.referenced_heroes
        }

        if plan.player_hero:

            heroes.add(plan.player_hero.casefold())

        checks["heroes"] = all(
            hero.casefold() in heroes
            for hero in case["heroes"]
        )

    for expected, actual in (
        ("opponents", plan.opponent_heroes),
        ("items", plan.referenced_items),
        ("abilities", plan.referenced_abilities),
        ("owned_items", plan.owned_items),
    ):

        if expected in case:

            checks[expected] = all(
                value.casefold() in {
                    item.casefold()
                    for item in actual
                }
                for value in case[expected]
            )

    if "budget" in case:

        checks["budget"] = (
            plan.budget == case["budget"]
        )

    if "phase" in case:

        checks["phase"] = (
            plan.phase.value == case["phase"]
        )

    return checks


def run_live(database_path, model):

    print(
        "\n========== LIVE QUERY PLANNING ==========\n"
    )

    planner = QueryPlanner(
        QueryPlannerConfig(model=model)
    )

    executor = QueryExecutor(
        KnowledgeRetriever(database_path)
    )

    results = []

    for case in LIVE_CASES:

        result = planner.plan(
            case["question"],
            gameplay_context=case.get("context"),
        )

        checks = {}

        execution = None

        execution_error = None

        if result.success:

            checks = evaluate_case(
                case, result.plan
            )

            try:

                execution = executor.execute(
                    result.plan
                ).to_dict()

            except Exception as error:

                execution_error = str(error)

        passed = (
            result.success
            and all(checks.values())
            and execution_error is None
        )

        entry = {
            "case": case,
            "planning": result.to_dict(),
            "checks": checks,
            "passed": passed,
            "execution_error": execution_error,
            "execution": execution,
        }

        results.append(entry)

        print(
            f"{'PASS' if passed else 'FAIL'}: "
            f"{case['name']} "
            f"({result.processing_ms:.2f} ms)"
        )

        if result.plan:

            print(
                json.dumps(
                    result.plan.to_dict(),
                    indent=2,
                )
            )

        if not passed:

            print("Checks:", checks)

            print(
                "Error:",
                result.error or execution_error,
            )

    successful = [
        item["planning"]["processing_ms"]
        for item in results
        if item["planning"]["success"]
    ]

    summary = {
        "model": model,
        "total_cases": len(results),
        "valid_plans": len(successful),
        "passed_cases": sum(
            item["passed"]
            for item in results
        ),
        "mean_planning_ms": (
            round(mean(successful), 4)
            if successful else None
        ),
        "maximum_planning_ms": (
            max(successful)
            if successful else None
        ),
        "mean_warm_planning_ms": (
            round(mean(successful[1:]), 4)
            if len(successful) > 1
            else None
        ),
        "patch_verified": False,
    }

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output = (
        Path("data/validation/query_planner")
        / timestamp
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = output / "report.json"

    report_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "results": results,
            },
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        "\n========== SUMMARY ==========\n"
    )

    print(json.dumps(summary, indent=2))

    print("\nReport:", report_path)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
    )

    parser.add_argument(
        "--executor",
        action="store_true",
    )

    parser.add_argument(
        "--database",
        type=Path,
        default=Path(
            "data/knowledge/deadlock.sqlite3"
        ),
    )

    parser.add_argument(
        "--model",
        default="qwen3-vl:8b-instruct",
    )

    args = parser.parse_args()

    started = time.perf_counter()

    run_synthetic_tests()

    if args.executor or args.live:

        run_executor_tests(args.database)

    if args.live:

        run_live(
            args.database,
            args.model,
        )

    print(
        f"\nTotal duration: "
        f"{time.perf_counter() - started:.3f}s"
    )


if __name__ == "__main__":

    main()
