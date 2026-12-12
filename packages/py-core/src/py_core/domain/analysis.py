"""Filter-set canonicalization and digest (spec 010 T015, data-model.md §6).

This is the Python half of a two-implementation contract. `app.analysis_filter_hash`
in `supabase/migrations/0027_analysis_functions.sql` is the other half, and the two
MUST produce the same digest for the same filter set: the API hashes a request to
find an existing snapshot, and the worker and the inline-compute path hash the same
question in SQL. A divergence would not raise anywhere — it would silently halve the
reuse rate, every lookup missing a snapshot that is sitting right there. That is why
`apps/api/tests/fixtures/analysis/filter_sets.json` is shared by the pytest here and
by pgTAP `204_analysis_filter_hash`, rather than each side inventing its own cases.

The canonical form is built as an explicit string rather than with `json.dumps`,
mirroring the SQL. `json.dumps(..., separators=(",", ":"), sort_keys=True)` would be
close but not equal: rule 3 fixes a key order that is *not* alphabetical
(`competitor_ids, granularity, period_start, region_id, product_category_id,
project_id`), so sorting keys would reorder three of the six and change every digest.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Final
from uuid import UUID

__all__ = [
    "GRANULARITIES",
    "MAX_COMPETITORS",
    "CanonicalFilterSetError",
    "canonical_filter_set",
    "filter_hash",
]

#: The whole of FR-002a: no custom range, no rolling window.
GRANULARITIES: Final = frozenset({"month", "quarter", "year"})

#: FR-012. The API refuses an eleventh competitor with
#: `comparison_too_many_competitors` 422 and never truncates. The ceiling is
#: enforced here, at the API boundary, and deliberately NOT in
#: `app.analysis_filter_hash`: data-model.md §6 rule 5 assigns it to the API, and
#: the contract's §9 SQLSTATE map gives a database-side refusal no slug.
MAX_COMPETITORS: Final = 10

#: Rule 3: exactly this order. Not alphabetical — see the module docstring.
_KEY_ORDER: Final = (
    "competitor_ids",
    "granularity",
    "period_start",
    "region_id",
    "product_category_id",
    "project_id",
)

_NULLABLE_UUID_KEYS: Final = ("region_id", "product_category_id", "project_id")


class CanonicalFilterSetError(ValueError):
    """A filter set that cannot be canonicalized.

    Raised rather than coerced. A filter set that is nearly valid must not be
    hashed into a plausible-looking digest, because the digest is an identity: a
    silently-repaired filter set would occupy a row of its own and answer a
    question nobody asked.
    """


def _uuid_text(value: Any, field: str) -> str:
    """Validate and normalize one uuid to its canonical lower-case text form.

    Normalization is load-bearing, not cosmetic: 'A1B2…' and 'a1b2…' are the same
    id and must reach the same snapshot. `UUID(...)` accepts either and `str()`
    renders one spelling, exactly as the SQL side's `::uuid::text` does.
    """
    if isinstance(value, UUID):
        return str(value)
    if not isinstance(value, str):
        raise CanonicalFilterSetError(f"{field} must be a uuid, got {type(value).__name__}")
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise CanonicalFilterSetError(f"{field} is not a uuid: {value!r}") from exc


def canonical_filter_set(filters: dict[str, Any]) -> str:
    """Render a filter set in the canonical form of data-model.md §6.

    The returned string is what gets digested, and it is returned rather than kept
    private because `analysis_snapshots.filters` stores it verbatim: FR-002 has to
    state which filter set produced a figure, and FR-011's drill-through has to
    reconstruct the query, neither of which is possible from a digest.
    """
    if not isinstance(filters, dict):
        raise CanonicalFilterSetError("the filter set must be a mapping")

    unknown = set(filters) - set(_KEY_ORDER)
    if unknown:
        # Refused, not ignored. An unknown key is either a typo for a real filter
        # — in which case the request is narrower than the caller believes and the
        # figure would be wrong — or a filter this spec does not implement.
        raise CanonicalFilterSetError(f"unknown filter keys: {sorted(unknown)}")

    # Rule 1: sorted ascending as text, duplicates removed. {A,B} and {B,A} are the
    # same question and must hit the same stored figure. Our own company is implicit
    # (FR-001) and never listed, so including it would let two identical questions
    # hash differently.
    raw_ids = filters.get("competitor_ids") or []
    if isinstance(raw_ids, (str, bytes)) or not hasattr(raw_ids, "__iter__"):
        raise CanonicalFilterSetError("competitor_ids must be a sequence")
    ids = sorted({_uuid_text(v, "competitor_ids[]") for v in raw_ids})
    if len(ids) > MAX_COMPETITORS:
        raise CanonicalFilterSetError(
            f"at most {MAX_COMPETITORS} competitors (FR-012), got {len(ids)}"
        )

    granularity = filters.get("granularity")
    if granularity not in GRANULARITIES:
        raise CanonicalFilterSetError(
            f"granularity must be one of {sorted(GRANULARITIES)}, got {granularity!r}"
        )

    # Rule 2: the first day of the period, in the tenant's timezone. The tenant's
    # timezone is not needed *here* — the caller has already resolved the period to
    # its first day, and `app.analysis_period_bounds` is what turns this date into
    # an instant range. What this function must not do is accept a date that is not
    # a period start, or two filter sets would describe one period.
    period_start = filters.get("period_start")
    if isinstance(period_start, date):
        period_text = period_start.isoformat()
    elif isinstance(period_start, str):
        try:
            period_text = date.fromisoformat(period_start).isoformat()
        except ValueError as exc:
            raise CanonicalFilterSetError(
                f"period_start is not an ISO date: {period_start!r}"
            ) from exc
    else:
        raise CanonicalFilterSetError("period_start must be a date or ISO date string")

    parts = [
        '"competitor_ids":[' + ",".join(f'"{i}"' for i in ids) + "]",
        f'"granularity":"{granularity}"',
        f'"period_start":"{period_text}"',
    ]
    # Rule 3: a null is WRITTEN, never omitted. An absent key and an explicit null
    # must not hash differently, which is why `.get()` collapses both to None here
    # exactly as SQL's `->>` yields NULL for both.
    for key in _NULLABLE_UUID_KEYS:
        value = filters.get(key)
        parts.append(f'"{key}":null' if value is None else f'"{key}":"{_uuid_text(value, key)}"')

    return "{" + ",".join(parts) + "}"


def filter_hash(filters: dict[str, Any]) -> str:
    """sha256 hex of the canonical filter set (rule 4).

    The SQL side uses `pg_catalog.sha256`, the in-core digest, which is byte-identical
    to pgcrypto's `digest(..., 'sha256')`; both hash the UTF-8 bytes of the same
    canonical string, so the two hex digests are equal by construction and the paired
    test proves it rather than hoping for it.
    """
    return hashlib.sha256(canonical_filter_set(filters).encode("utf-8")).hexdigest()


def drill_through_target(
    company_id: str | UUID, dimension: str, filters: dict[str, Any]
) -> dict[str, Any]:
    """The read path behind one comparison figure (spec 010 T036a, FR-011).

    Every figure's drill-through resolves to spec 004's `GET
    /companies/{company_id}/{dimension}` read path, called AS THE CALLER — no
    new endpoint, no server-side proxy (research R15). The target is built from
    the figure's own filter set and dimension, so the record list a reviewer
    opens answers exactly the question the figure answers.

    Its row count must equal **that company's own** count in the figure -
    `prices[company_id].records`, `presence[company_id].locations` - and NOT the
    set-wide `record_counts` total, which is the sum across the comparison set.
    This is SC-004 as amended under C16; the pre-amendment wording compared a
    per-company row count against a set total and could not hold.
    

    `dimension` is the drill-through's scope for that figure — e.g. a price
    figure drills into `prices`, a feature row into `features`, presence into
    `locations` — restricted to the one company the figure is about.
    """
    return {
        "path": f"/companies/{company_id}/{dimension}",
        "params": {
            "period_start": filters.get("period_start"),
            "granularity": filters.get("granularity"),
            "region_id": filters.get("region_id"),
            "product_category_id": filters.get("product_category_id"),
            "project_id": filters.get("project_id"),
        },
    }
