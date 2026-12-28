"""What the published document says about the market-data record routes.

The models state a body's fields; this module adds the rules a model cannot
state and the problems each operation can answer, one operation at a time, so
the document never advertises another route's slug. `routers/records.py`
registers the routes and passes these on as `openapi_extra`.
"""

from __future__ import annotations

from typing import Any

from py_core.domain.market_data import Dimension

from api.schemas.market_data import DeleteReason
from api.schemas.patch_body import openapi_body

__all__ = ["body_extra", "delete_extra", "list_extra", "read_extra"]

#: The FX problems an FX write can answer besides `validation_failed`
#: (http-api.md §FX rates), published by `contract.openapi_document`.
_FX_PROBLEMS = {
    "409": ["base_currency_moved"],
    "422": ["expected_base_currency_required"],
}
#: The named 422s EVERY market-data write can answer: a body naming
#: `review_state` (refused by `read_body` before validation) and a provenance
#: method whose writer does not exist yet (0015's manual-only trigger).
#: Declared per operation so the document never advertises another route's
#: slug. `cross_tenant_reference` is added per dimension below -- `companies`
#: has no composite FK to another tenant-owned table, so it cannot answer it.
_WRITE_422 = ["review_state_not_writable", "provenance_method_not_yet_supported"]

#: market-share: exactly one non-null subject (FR-009). Inside `allOf` so the
#: generated client keeps the shared properties (a top-level `oneOf` becomes a
#: bare union there); validators still enforce it.
_SUBJECTS = ("subject_company_id", "subject_product_id", "subject_region_id")
_ONE_SUBJECT = {
    "oneOf": [
        {
            "required": [chosen],
            "properties": {
                s: (
                    {"type": "string", "format": "uuid"}
                    if s == chosen
                    else {"type": "null"}
                )
                for s in _SUBJECTS
            },
        }
        for chosen in _SUBJECTS
    ]
}


#: A decimal sent as a string: plain or exponent notation, as `Decimal` parses
#: it. The precision limits are stated per field in `_DECIMAL_LIMITS`.
_DECIMAL_TEXT = r"^-?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?$"
_OFFER_VALUE = (
    "Above 0; at most 100 when `value_kind` is `percent`. "
    "At most 4 decimal places and 18 digits in all; refused, never rounded."
)
_DECIMAL_LIMITS = {
    "spend_estimate": "0 or more, at most 4 decimal places and 18 digits in all; "
    "refused, never rounded.",
    "amount": "At most 4 decimal places and 18 digits in all; refused, never rounded.",
    "rate_to_base": "Positive; at most 38 digits in fixed-point form.",
    "value": "Between 0 and 1; at most 38 digits in fixed-point form.",
    "confidence": "Between 0 and 1, at most 2 decimal places.",
}

#: `lat`/`long`: two numbers (set the point), two nulls (clear it), or neither
#: key (create: no point; PATCH: unchanged). `dependentRequired` alone checks
#: only that both KEYS are present, not that their values agree.
_POINT = {
    "oneOf": [
        {
            "required": ["lat", "long"],
            "properties": {"lat": {"type": "number"}, "long": {"type": "number"}},
        },
        {
            "required": ["lat", "long"],
            "properties": {"lat": {"type": "null"}, "long": {"type": "null"}},
        },
        {"not": {"anyOf": [{"required": ["lat"]}, {"required": ["long"]}]}},
    ]
}


def read_extra(dim: Dimension) -> dict[str, Any] | None:
    """What a read can answer besides its row."""
    if not dim.analysis_only:
        return None
    return {"x-problems": {"403": ["role_not_permitted"]}}


def list_extra(dim: Dimension) -> dict[str, Any] | None:
    """The same for a list, which may also take a period."""
    extra = read_extra(dim)
    if "period_start" not in dim.filters:
        return extra
    return {
        "x-problems": {
            **(extra or {}).get("x-problems", {}),
            "422": ["analysis_granularity_invalid", "analysis_period_invalid"],
        }
    }


def _tighten_decimals(properties: dict[str, Any]) -> None:
    """Publish each decimal field's accepted string syntax and limits."""
    for name, limits in _DECIMAL_LIMITS.items():
        field = properties.get(name)
        if not field:
            continue
        for branch in field.get("anyOf", []):
            if branch.get("type") == "string":
                branch["pattern"] = _DECIMAL_TEXT
        field["description"] = limits


#: What one dimension's writes can answer besides `_WRITE_422`: its own
#: constraints and triggers, by the slug `map_sqlstate` gives them.
_OWN_422: dict[str, list[str]] = {
    # 0061's category check (a segment needs a company subject) and 0060's
    # period-label trigger.
    "market-share": [
        "market_share_subject_invalid",
        "category_requires_company",
        "period_label_invalid",
    ],
    # campaigns_dates_chk, promotions_dates_chk (FR-019), and
    # promotions_same_company_*: what an offer names is another company's.
    "campaigns": ["date_range_invalid"],
    "promotions": ["date_range_invalid", "company_mismatch"],
    # store_images_subject_chk: exactly one of product_id and location_id.
    "store-images": ["picture_subject_required"],
    "fx-rates": ["expected_base_currency_required"],
}
_OWN_409: dict[str, list[str]] = {
    # companies_own_unique_per_tenant, on create or kind -> own.
    "companies": ["own_company_exists"],
    # products_*_sku_key.
    "products": ["duplicate_sku"],
    # base_currency_moved (P0023) and the (tenant, currency, valid_from) key.
    "fx-rates": ["base_currency_moved", "duplicate_fx_rate"],
}


def _write_problems(dim: Dimension, *, create: bool) -> dict[str, list[str]]:
    """Per operation: only what THIS write can answer."""
    crossing = [] if dim.slug == "companies" else ["cross_tenant_reference"]
    problems = {"422": [*_WRITE_422, *crossing, *_OWN_422.get(dim.slug, [])]}
    if dim.has_place:
        # A Field Supervisor's record outside their regions (ADR 0020).
        problems["403"] = ["out_of_scope"]
    conflicts = list(_OWN_409.get(dim.slug, []))
    if not create and not dim.fx:
        # spec 005 T022: an `approved` target routes through the approved-edit
        # policies, so the edit can also answer the
        # Analyst-under-`allow_with_audit` refusal and the concurrent-reopen
        # 409.
        problems["403"] = ["forbidden", *problems.get("403", [])]
        conflicts.append("invalid_transition")
    if conflicts:
        problems["409"] = conflicts
    return problems


def body_extra(dim: Dimension, model: Any, *, create: bool) -> dict[str, Any]:
    """`openapi_extra` for a write body: the model, plus the rules the model
    alone cannot state (review findings: the document must say what the
    route enforces)."""
    extra = openapi_body(model)
    schema = extra["requestBody"]["content"]["application/json"]["schema"]
    properties = schema.get("properties", {})
    _tighten_decimals(properties)
    if dim.slug == "promotions":
        properties["value"]["description"] = _OFFER_VALUE
    if dim.fx:
        schema["required"] = [*schema.get("required", []), "expected_base_currency"]
        # Non-null: a null expectation cannot authorize the write (0055).
        properties["expected_base_currency"] = {
            "type": "string",
            "pattern": r"^[A-Z]{3}$",
            "description": "The base currency this rate was computed against.",
        }
    if dim.geo:
        schema.setdefault("allOf", []).append(_POINT)
        schema["description"] = (
            "`lat` and `long` together, or neither; on PATCH two explicit "
            "nulls clear the point and omitting both leaves it unchanged."
        )
    if dim.slug == "market-share" and create:
        schema.setdefault("allOf", []).append(_ONE_SUBJECT)
    elif dim.slug == "market-share":
        schema["description"] = (
            "Exactly one subject must be set on the row AFTER the patch "
            "(market_share_subject_invalid otherwise)."
        )
    extra["x-problems"] = _write_problems(dim, create=create)
    return extra


def delete_extra(dim: Dimension) -> dict[str, Any]:
    if dim.fx:
        return {
            "x-problems": _FX_PROBLEMS,
            "x-required-headers": ["X-Expected-Base-Currency"],
        }
    return {
        # Optional: a bodyless DELETE is conformant for the non-approved rows
        # (spec 005 T022); the reason is demanded at runtime only when the
        # target is `approved`.
        **openapi_body(DeleteReason, required=False),
        # spec 005 T022: an approved target answers the approved-path refusals
        # too -- the reason rule (422 carries the ValidationProblem already)
        # and the Owner/Admin gate (403). company_in_use is companies'
        # RESTRICT parent; `conflict` is the mapper's fallback for any other
        # blocked parent.
        "x-problems": {
            "403": ["forbidden"],
            "409": [
                "invalid_transition",
                "conflict",
                *(["company_in_use"] if dim.slug == "companies" else []),
            ],
        },
    }
