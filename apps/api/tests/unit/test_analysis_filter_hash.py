"""The Python half of the filter-hash contract (spec 010 T015, data-model.md §6).

This drives `py_core.domain.analysis` with the cases in
`tests/fixtures/analysis/filter_sets.json` — the same file pgTAP
`204_analysis_filter_hash.sql` drives `app.analysis_filter_hash` with. Contract
rule 4 requires the two to produce the same digest for the same filter set, and a
divergence raises nothing anywhere: it silently halves the snapshot reuse rate,
every lookup missing a row that is sitting right there. One shared fixture is what
makes agreement provable instead of hopeful — neither side can quietly drift onto
cases the other does not run.

The fixture's `digest` values are therefore the contract, not a snapshot of current
behaviour. If a change here makes them fail, the question is whether the canonical
form was meant to change — and if it was, the SQL function, the fixture and 204
change together, in one commit, because every stored `filter_hash` is invalidated
by such a change.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from py_core.domain.analysis import (
    MAX_COMPETITORS,
    CanonicalFilterSetError,
    canonical_filter_set,
    filter_hash,
)

FIXTURE = Path(__file__).parent.parent / "fixtures" / "analysis" / "filter_sets.json"


def _load() -> list[dict[str, Any]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def _filters(case: dict[str, Any]) -> dict[str, Any]:
    """The case's filter set, with the uppercase variant applied.

    The fixture stores that case's ids in canonical lower case and flags it, rather
    than storing them uppercased, so a reader can see at a glance that it is the
    same question as its baseline.
    """
    filters = dict(case["filters"])
    if case.get("uppercase_competitor_ids"):
        filters["competitor_ids"] = [i.upper() for i in filters["competitor_ids"]]
    return filters


CASES = _load()
BY_NAME = {c["name"]: c for c in CASES}


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_digest_matches_fixture(case: dict[str, Any]) -> None:
    """Every case reproduces the digest recorded in the shared fixture."""
    assert filter_hash(_filters(case)) == case["digest"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_canonical_form_matches_fixture(case: dict[str, Any]) -> None:
    """And the canonical string too, so a failure says WHICH rule broke.

    Comparing only digests would report an opaque hex mismatch; comparing the
    canonical form shows the key that moved, the id that was not sorted, or the
    null that was omitted.
    """
    assert canonical_filter_set(_filters(case)) == case["canonical"]


@pytest.mark.parametrize(
    "case", [c for c in CASES if c.get("same_digest_as")], ids=lambda c: c["name"]
)
def test_equivalences_hold(case: dict[str, Any]) -> None:
    """The rules stated as equivalences: reordering, duplication, case, omitted nulls."""
    baseline = BY_NAME[case["same_digest_as"]]
    assert filter_hash(_filters(case)) == filter_hash(_filters(baseline))


def test_canonical_form_has_no_whitespace() -> None:
    """Rule 3. `json.dumps` defaults would insert spaces and change every digest."""
    for case in CASES:
        canonical = canonical_filter_set(_filters(case))
        assert " " not in canonical
        assert "\n" not in canonical


def test_key_order_is_fixed_and_not_alphabetical() -> None:
    """Rule 3's order is a deliberate sequence, not `sort_keys=True`.

    Worth pinning: `json.dumps(..., sort_keys=True)` looks like the obvious
    implementation and would reorder three of the six keys, changing every digest
    while still producing something that reads like valid canonical JSON.
    """
    canonical = canonical_filter_set(_filters(BY_NAME["all_filters_populated"]))
    positions = [
        canonical.index(f'"{key}":')
        for key in (
            "competitor_ids",
            "granularity",
            "period_start",
            "region_id",
            "product_category_id",
            "project_id",
        )
    ]
    assert positions == sorted(positions)
    assert canonical != json.dumps(
        json.loads(canonical), separators=(",", ":"), sort_keys=True
    )


def test_distinct_questions_do_not_collide() -> None:
    digests = {c["name"]: filter_hash(_filters(c)) for c in CASES}
    # The five equivalence cases collapse onto their baseline by design; everything
    # else must stay distinct, or one question's figure would be served for another.
    equivalent = {c["name"] for c in CASES if c.get("same_digest_as")}
    distinct = {n: d for n, d in digests.items() if n not in equivalent}
    assert len(set(distinct.values())) == len(distinct)


@pytest.mark.parametrize(
    ("filters", "because"),
    [
        (
            {
                "competitor_ids": ["not-a-uuid"],
                "granularity": "month",
                "period_start": "2026-01-01",
            },
            "a non-uuid competitor id",
        ),
        (
            {
                "competitor_ids": [],
                "granularity": "fortnight",
                "period_start": "2026-01-01",
            },
            "a granularity outside FR-002a's three",
        ),
        (
            {
                "competitor_ids": [],
                "granularity": "month",
                "period_start": "not-a-date",
            },
            "a period_start that is not an ISO date",
        ),
        ({"competitor_ids": [], "granularity": "month"}, "a missing period_start"),
        (
            {
                "competitor_ids": [],
                "granularity": "month",
                "period_start": "2026-01-01",
                "competitor_id": "11111111-1111-4111-8111-111111111111",
            },
            "an unknown key, which is either a typo for a real filter or an unimplemented one",
        ),
    ],
)
def test_malformed_filter_sets_are_refused(
    filters: dict[str, Any], because: str
) -> None:
    """Refused, never coerced: the digest is an identity, so a silently repaired
    filter set would occupy a row of its own and answer a question nobody asked."""
    with pytest.raises(CanonicalFilterSetError):
        filter_hash(filters)


def test_competitor_ceiling_is_enforced_here() -> None:
    """FR-012. The ceiling lives at the API boundary, not in the SQL function.

    data-model.md §6 rule 5 assigns the refusal to the API, which answers
    `comparison_too_many_competitors` 422 and never truncates. `app.analysis_filter_hash`
    deliberately does not duplicate it: the contract's §9 SQLSTATE map gives a
    database-side refusal no slug, so it would surface as an unmapped 500.
    """
    too_many = {
        "competitor_ids": [
            f"00000000-0000-4000-8000-{i:012d}" for i in range(MAX_COMPETITORS + 1)
        ],
        "granularity": "month",
        "period_start": "2026-01-01",
    }
    with pytest.raises(CanonicalFilterSetError, match="at most 10 competitors"):
        filter_hash(too_many)

    at_limit = dict(too_many)
    at_limit["competitor_ids"] = too_many["competitor_ids"][:MAX_COMPETITORS]
    assert len(filter_hash(at_limit)) == 64
