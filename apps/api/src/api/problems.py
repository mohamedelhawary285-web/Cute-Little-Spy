"""RFC 9457 problem catalogue and the SQLSTATE→slug map.

Catalogue: `contracts/http-api.md` §4 of spec `001` (frozen, twenty slugs
including the two reserved for spec `005`) extended by spec `004`'s seven new
slugs (`contracts/http-api.md` §"New problem slugs"). The frontend branches on
these slugs, so the set is part of the contract — same closed-set rule as the
audit-action registry.

Mapping: `contracts/sql-interface.md` §5 (spec `001`) extended by §8 (spec
`004`). The extension's rule is load-bearing: several conditions share a
SQLSTATE, so `own_company_exists` and `market_share_subject_invalid` are
selected by **constraint identity or operation context**, never by SQLSTATE
alone — while the unrelated `23505` (a duplicate that matches no mapped
constraint) and `23514` (a CHECK rejection, e.g. a review rating outside 1–5)
keep their existing generic outcomes.

`detail` is localised elsewhere (`Accept-Language`); it never names another
tenant, an address, a token or a raw database message — the mapper only ever
returns a slug and a status, so a database message cannot leak through it.
"""

from __future__ import annotations

# slug → HTTP status. Frozen by spec 001 §4; spec 004 appends.
PROBLEMS: dict[str, int] = {
    # spec 001 §4
    "unauthenticated": 401,
    "tenant_header_missing": 400,
    "tenant_not_member": 403,
    "tenant_suspended": 423,
    "forbidden": 403,
    "out_of_scope": 403,
    "not_found": 404,
    "validation_failed": 422,
    "conflict": 409,
    "last_owner_protected": 409,
    "invitation_invalid": 400,
    "rate_limited": 429,
    "redirect_not_allowed": 400,
    "payload_too_large": 413,
    "internal_error": 500,
    "region_hierarchy_invalid": 422,
    "region_in_use": 409,
    "assignment_target_not_yet_supported": 422,
    "assignment_role_invalid": 422,
    "platform_admin_conflict": 409,
    # reserved by spec 001 §4, implemented by spec 005
    "self_approval_forbidden": 409,
    "invalid_transition": 409,
    # spec 004 — market data
    "review_state_not_writable": 422,
    "provenance_method_not_yet_supported": 422,
    "market_share_subject_invalid": 422,
    "own_company_exists": 409,
    "cross_tenant_reference": 422,
    "company_in_use": 409,
    "duplicate_sku": 409,
    "duplicate_fx_rate": 409,
    # spec 010 — analysis routes (contracts/http-api.md §6)
    "comparison_too_many_competitors": 422,
    "comparison_no_competitors": 422,
    "analysis_granularity_invalid": 422,
    "analysis_period_invalid": 422,
    "role_not_permitted": 403,
    "not_a_member": 403,
}

# SQLSTATEs that identify their condition on their own: each code is raised by
# exactly one mechanism, so the mapping is direct (spec 001 §5 rows, plus the
# two spec 004 guard codes whose `constraint` field names the raising trigger).
SQLSTATE_SLUGS: dict[str, str] = {
    "28000": "unauthenticated",
    "P0001": "last_owner_protected",
    "P0002": "invitation_invalid",
    "P0005": "platform_admin_conflict",
    "P0006": "region_hierarchy_invalid",  # reason: cycle
    "P0007": "region_hierarchy_invalid",  # reason: depth_exceeded
    "P0008": "assignment_role_invalid",
    # spec 004 §8 — raised by named triggers, unambiguous by code
    "P0009": "review_state_not_writable",
    "P0010": "provenance_method_not_yet_supported",
}

# 23503/23505/23514 are shared by several conditions; resolved by constraint
# identity and operation context (spec 004 §8), with the spec 001 §5 fallback
# (`conflict`) preserved for anything unmapped.
_CONSTRAINT_SLUGS: tuple[tuple[str, str], ...] = (
    # spec 001 §5 — regions
    ("regions_tenant_id_parent_region_id_fkey", "region_hierarchy_invalid"),
    # spec 004 §8 — market data, by constraint name pattern
    ("companies_own_unique_per_tenant", "own_company_exists"),
    ("fx_rates_", "duplicate_fx_rate"),  # (tenant_id, currency, valid_from) unique
    ("products_", "duplicate_sku"),  # products_*_sku_key
)


def _slug_for_23505(constraint: str) -> str:
    if constraint == "companies_own_unique_per_tenant":
        return "own_company_exists"
    if constraint.startswith("products_") and constraint.endswith("_sku_key"):
        return "duplicate_sku"
    if constraint.startswith("fx_rates_") and constraint.endswith("_key"):
        return "duplicate_fx_rate"
    # Unrelated 23505 keeps the existing generic outcome (spec 001 §5).
    return "conflict"


def _slug_for_23503(constraint: str, operation: str) -> str:
    if "parent_region_id" in constraint:
        return "region_hierarchy_invalid"  # reason: cross_tenant_parent
    if operation == "DELETE":
        # The only RESTRICT parent in spec 004 is products → companies; a
        # delete of a company that still has products.
        return "company_in_use"
    # A composite child→parent FK crossed tenants on INSERT/UPDATE.
    return "cross_tenant_reference"


def map_sqlstate(sqlstate: str, constraint: str = "", operation: str = "") -> str:
    """Return the problem slug for a database error.

    `constraint` is the error's constraint field (may be empty for raised
    exceptions); `operation` is "INSERT", "UPDATE" or "DELETE" where the
    mapping is context-sensitive (spec 004 §8).
    """
    slug = SQLSTATE_SLUGS.get(sqlstate)
    if slug:
        return slug
    if sqlstate == "23514":
        if constraint.startswith("market_share_") and constraint.endswith(
            "_subject_chk"
        ):
            return "market_share_subject_invalid"
        # Unrelated CHECK rejections (e.g. reviews.rating outside 1–5) keep
        # their existing outcome.
        return "validation_failed"
    if sqlstate == "23505":
        return _slug_for_23505(constraint)
    if sqlstate == "23503":
        return _slug_for_23503(constraint, operation)
    return "internal_error"


# ---------------------------------------------------------------------------
# The RFC 9457 response (spec 001 T028, T034)
# ---------------------------------------------------------------------------
# `detail` never names another tenant, an email address, a token or a database
# message. The mapper above only ever returns a slug and a status, so a
# database message cannot reach a body through it -- and `problem()` takes no
# free-text argument from a caller for the same reason. A handler that wants to
# say more adds a `reason` from the closed set the catalogue names, never prose.

from typing import Any  # noqa: E402

from fastapi import HTTPException, Request  # noqa: E402

#: Human-readable titles. Stable strings, not localised: `title` identifies the
#: problem type for a developer reading a log, while `detail` is what gets
#: localised through `Accept-Language`.
TITLES: dict[str, str] = {
    "unauthenticated": "Authentication required",
    "tenant_header_missing": "X-Tenant-Id header required",
    "tenant_not_member": "Not a member of that tenant",
    "tenant_suspended": "Tenant suspended",
    "forbidden": "Insufficient role",
    "out_of_scope": "Outside assigned scope",
    "not_found": "Not found",
    "validation_failed": "Validation failed",
    "conflict": "Conflict",
    "rate_limited": "Too many requests",
    "internal_error": "Internal error",
    # spec 010 — analysis routes (contracts/http-api.md §6)
    "comparison_too_many_competitors": "Too many competitors",
    "comparison_no_competitors": "No competitors selected",
    "analysis_granularity_invalid": "Granularity invalid",
    "analysis_period_invalid": "Period start invalid",
    "role_not_permitted": "Role not permitted",
    "not_a_member": "Not a member of that tenant",
}


class ProblemException(HTTPException):
    """An RFC 9457 problem, carried as an exception so a dependency can raise it.

    FastAPI dependencies cannot return a response, so the pipeline has to raise.
    Subclassing HTTPException means the framework's own handling path still
    applies and the app factory's handler renders the problem document.
    """

    def __init__(
        self,
        slug: str,
        *,
        status: int,
        instance: str,
        errors: list[dict[str, Any]] | None = None,
        reason: str | None = None,
    ) -> None:
        super().__init__(status_code=status)
        self.slug = slug
        self.instance = instance
        self.errors = errors
        self.reason = reason

    def body(self) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "type": f"/problems/{self.slug}",
            "title": TITLES.get(self.slug, self.slug.replace("_", " ").title()),
            "status": self.status_code,
            "detail": TITLES.get(self.slug, self.slug),
            "instance": self.instance,
        }
        if self.errors is not None:
            doc["errors"] = self.errors
        if self.reason is not None:
            doc["reason"] = self.reason
        return doc


def problem(
    request: Request,
    slug: str,
    *,
    errors: list[dict[str, Any]] | None = None,
    reason: str | None = None,
) -> ProblemException:
    """Build the problem for `slug`, with the request id as `instance`.

    Raises on an unknown slug rather than defaulting to 500: the catalogue is
    frozen and the frontend branches on these values, so a typo must fail in
    development instead of shipping a slug no client handles.
    """
    if slug not in PROBLEMS:
        raise KeyError(
            f"{slug!r} is not in the frozen problem catalogue; add it to "
            "contracts/http-api.md §4 first"
        )
    return ProblemException(
        slug,
        status=PROBLEMS[slug],
        instance=getattr(request.state, "request_id", "unknown"),
        errors=errors,
        reason=reason,
    )
