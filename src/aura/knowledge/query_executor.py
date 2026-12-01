
from __future__ import annotations

import time

from dataclasses import dataclass

from aura.knowledge.query_plan import (
    GamePhase,
    QueryIntent,
    QueryPlan,
)

from aura.knowledge.retrieval import (
    KnowledgeRetriever,
    KnowledgeEvidence,
    normalise,
)


@dataclass(frozen=True)
class QueryExecutionResult:

    evidence: tuple[KnowledgeEvidence, ...]

    resolved_entities: dict

    unresolved_entities: tuple[str, ...]

    warnings: tuple[str, ...]

    processing_ms: float

    def to_dict(self) -> dict:

        return {
            "evidence": [
                item.to_dict()
                for item in self.evidence
            ],
            "resolved_entities": (
                self.resolved_entities
            ),
            "unresolved_entities": list(
                self.unresolved_entities
            ),
            "warnings": list(self.warnings),
            "processing_ms": self.processing_ms,
            "patch_verified": False,
        }


class QueryExecutor:

    BUILD_INTENTS = {
        QueryIntent.BUILD_RECOMMENDATION,
        QueryIntent.COUNTER_BUILD,
        QueryIntent.BUDGET_RECOMMENDATION,
    }

    def __init__(
        self,
        retriever: KnowledgeRetriever,
        semantic_search=None,
    ):

        self.retriever = retriever
        self.semantic_search = semantic_search

    def execute(
        self,
        plan: QueryPlan,
    ) -> QueryExecutionResult:

        started = time.perf_counter()

        evidence = {}

        resolved = {
            "player_hero": None,
            "opponent_heroes": [],
            "referenced_heroes": [],
            "referenced_items": [],
            "referenced_abilities": [],
            "owned_items": [],
        }

        unresolved = []

        warnings = []

        def add_evidence(item):

            previous = evidence.get(
                item.evidence_id
            )

            if (
                previous is None
                or item.relevance > previous.relevance
            ):

                evidence[item.evidence_id] = item

        def add_result(result):

            for item in result.evidence:

                add_evidence(item)

            warnings.extend(result.warnings)

        def resolve(identifier, entity_type):

            if entity_type == "hero":

                result = self.retriever.resolve_hero(
                    identifier
                )

            else:

                result = self.retriever.resolve_item(
                    identifier
                )

            exact = [
                item
                for item in result.evidence
                if item.match_type in {
                    "exact_id",
                    "exact_name",
                }
            ]

            if len(exact) != 1:

                unresolved.append(
                    f"{entity_type}:{identifier}"
                )

                warnings.append(
                    f"Could not confirm "
                    f"{entity_type}: {identifier}"
                )

                return None

            item = exact[0]

            add_evidence(item)

            return item

        def resolve_hero(identifier):

            item = resolve(identifier, "hero")

            if item is not None:

                add_result(
                    self.retriever.get_abilities(
                        item.entity_id
                    )
                )

            return item

        def finish():

            return QueryExecutionResult(
                evidence=tuple(evidence.values()),
                resolved_entities=resolved,
                unresolved_entities=tuple(
                    dict.fromkeys(unresolved)
                ),
                warnings=tuple(
                    dict.fromkeys(warnings)
                ),
                processing_ms=round(
                    (
                        time.perf_counter() - started
                    ) * 1000,
                    4,
                ),
            )

        if plan.clarification_needed:

            warnings.append(
                plan.clarification_question
                or "Clarification required."
            )

            return finish()

        if plan.intents == (QueryIntent.UNKNOWN,):

            warnings.append(
                "No supported gameplay intent."
            )

            return finish()

        player = None

        if plan.player_hero:

            player = resolve_hero(
                plan.player_hero
            )

            if player is not None:

                resolved["player_hero"] = (
                    player.name
                )

        for field, identifiers in (
            (
                "opponent_heroes",
                plan.opponent_heroes,
            ),
            (
                "referenced_heroes",
                plan.referenced_heroes,
            ),
        ):

            for identifier in identifiers:

                item = resolve_hero(identifier)

                if item is not None:

                    resolved[field].append(
                        item.name
                    )

        owned_ids = set()

        for field, identifiers in (
            (
                "referenced_items",
                plan.referenced_items,
            ),
            (
                "owned_items",
                plan.owned_items,
            ),
        ):

            for identifier in identifiers:

                item = resolve(
                    identifier, "item"
                )

                if item is not None:

                    resolved[field].append(
                        item.name
                    )

                    if field == "owned_items":

                        owned_ids.add(
                            item.entity_id
                        )

        # Resolve ability names independently.
        # A shared ability name can be ambiguous.

        for name in plan.referenced_abilities:

            matches = [
                item
                for item in evidence.values()
                if (
                    item.entity_type == "ability"
                    and normalise(item.name)
                    == normalise(name)
                )
            ]

            if not matches:

                result = self.retriever.resolve_item(
                    name,
                    shop_only=False,
                    limit=100,
                )

                matches = [
                    item
                    for item in result.evidence
                    if (
                        item.match_type == "exact_name"
                        and item.data.get("type")
                        == "ability"
                    )
                ]

            if len(matches) == 1:

                item = matches[0]

                if item.entity_type != "ability":

                    item = KnowledgeEvidence(
                        evidence_id=(
                            f"ability:{item.entity_id}"
                        ),
                        entity_type="ability",
                        entity_id=item.entity_id,
                        name=item.name,
                        relevance=item.relevance,
                        match_type=item.match_type,
                        data=item.data,
                    )

                add_evidence(item)

                resolved[
                    "referenced_abilities"
                ].append(item.name)

            else:

                unresolved.append(
                    f"ability:{name}"
                )

        intents = set(plan.intents)

        wants_build = bool(
            intents & self.BUILD_INTENTS
        )

        build_hero = player
        if wants_build and build_hero is None and len(resolved["referenced_heroes"]) == 1:
            build_hero = next((e for e in evidence.values() if e.entity_type == "hero" and e.name == resolved["referenced_heroes"][0]), None)

        if wants_build and build_hero is not None:

            phases = (
                self.retriever.PHASES
                if plan.phase == GamePhase.UNKNOWN
                else (plan.phase.value,)
            )

            for phase in phases:

                result = (
                    self.retriever.get_popular_items(
                        build_hero.entity_id,
                        phase,
                        maximum_cost=plan.budget,
                        limit=8,
                    )
                )

                for item in result.evidence:

                    if item.entity_id not in owned_ids:

                        add_evidence(item)

                warnings.extend(result.warnings)

        terms = tuple(
            dict.fromkeys(
                (
                    *plan.search_terms,
                    *plan.desired_effects,
                )
            )
        )[:8]

        if wants_build:

            for term in terms:

                search = self.semantic_search.search if self.semantic_search else self.retriever.search_items
                result = search(
                    query=term,
                    maximum_cost=plan.budget,
                    limit=8,
                )

                for item in result.evidence:

                    if item.entity_id not in owned_ids:

                        add_evidence(item)

                warnings.extend(result.warnings)

        if (
            QueryIntent.BUDGET_RECOMMENDATION
            in intents
            and plan.budget is not None
            and not terms
        ):

            result = self.retriever.search_items(
                maximum_cost=plan.budget,
                limit=15,
            )

            for item in result.evidence:

                if item.entity_id not in owned_ids:

                    add_evidence(item)

            warnings.extend(result.warnings)

        if wants_build:

            warnings.append(
                "Retrieved items are candidates, "
                "not validated recommendations."
            )

        warnings.append(
            "Current patch compatibility "
            "has not been verified."
        )

        return finish()
