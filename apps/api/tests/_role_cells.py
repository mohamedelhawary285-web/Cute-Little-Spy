"""The matrix row and a harmless request for every operation with a role gate.

Used by `test_role_matrix.py`, which fails for a route without a cell.
"""

from __future__ import annotations

from typing import Any, Callable

import _market_data_fixtures as md

from py_core.domain.roles import OWN

Req = Callable[[dict[str, str]], tuple[str, str, dict[str, Any] | None]]
_Q = "granularity=month&period_start=2026-12-01"

#: operation -> (area, matrix op, refusal slug, harmless request)
CELLS: dict[str, tuple[str, str, str, Req]] = {
    "GET /me": ("me", OWN, "forbidden", lambda w: ("GET", "/me", None)),
    "PATCH /me": ("me", OWN, "forbidden", lambda w: ("PATCH", "/me", {})),
    "GET /tenant": (
        "tenant_settings",
        "R",
        "forbidden",
        lambda w: ("GET", "/tenant", None),
    ),
    "PATCH /tenant": (
        "tenant_settings",
        "U",
        "forbidden",
        lambda w: ("PATCH", "/tenant", {"default_locale": "en"}),
    ),
    "GET /members": ("members", "R", "forbidden", lambda w: ("GET", "/members", None)),
    "PATCH /members/{user_id}": (
        "members",
        "U",
        "forbidden",
        lambda w: ("PATCH", f"/members/{w['unknown']}", {"role": "analyst"}),
    ),
    "DELETE /members/{user_id}": (
        "members",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/members/{w['unknown']}", None),
    ),
    "POST /members/transfer-ownership": (
        "members",
        "transfer",
        "forbidden",
        lambda w: ("POST", "/members/transfer-ownership", {"to_user_id": w["unknown"]}),
    ),
    "GET /regions": ("regions", "R", "forbidden", lambda w: ("GET", "/regions", None)),
    "POST /regions": (
        "regions",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/regions",
            {
                "name_en": "Matrix",
                "name_ar": "Matrix",
                "country": "SA",
                "parent_region_id": w["unknown"],
            },
        ),
    ),
    "PATCH /regions/{id}": (
        "regions",
        "U",
        "forbidden",
        lambda w: ("PATCH", f"/regions/{w['unknown']}", {"name_en": "Matrix"}),
    ),
    "DELETE /regions/{id}": (
        "regions",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/regions/{w['unknown']}", None),
    ),
    "GET /assignments": (
        "assignments",
        "R",
        "forbidden",
        lambda w: ("GET", "/assignments?limit=200", None),
    ),
    "POST /assignments": (
        "assignments",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/assignments",
            {
                "user_id": w["supervisor"],
                "scope_type": "location",
                "location_id": w["unknown"],
            },
        ),
    ),
    "DELETE /assignments/{id}": (
        "assignments",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/assignments/{w['unknown']}", None),
    ),
    "GET /audit-log": (
        "audit_log",
        "R",
        "forbidden",
        lambda w: ("GET", "/audit-log", None),
    ),
    "GET /invitations": (
        "invitations",
        "R",
        "forbidden",
        lambda w: ("GET", "/invitations", None),
    ),
    "POST /invitations": (
        "invitations",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/invitations",
            {
                "email": "m@matrix.example",
                "role": "field_supervisor",
                "pending_assignments": [
                    {"scope_type": "location", "location_id": w["unknown"]}
                ],
            },
        ),
    ),
    "POST /invitations/{id}/resend": (
        "invitations",
        "U",
        "forbidden",
        lambda w: ("POST", f"/invitations/{w['unknown']}/resend", None),
    ),
    "DELETE /invitations/{id}": (
        "invitations",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/invitations/{w['unknown']}", None),
    ),
    "GET /analysis/comparison": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: (
            "GET",
            f"/analysis/comparison?{_Q}&competitor_ids={w['unknown']}",
            None,
        ),
    ),
    "GET /analysis/dashboard/executive": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: (
            "GET",
            f"/analysis/dashboard/executive?{_Q}&competitor_ids={w['unknown']}",
            None,
        ),
    ),
    # Spec 005: the review lifecycle. The transition probe is harmless by
    # construction (an unknown id: the allowed roles get the 404, the
    # refused ones the 403), the queue is readable by the reviewers, and
    # the bulk action's floor matches no row in this world's tenant.
    "GET /reviews/queue": (
        "review_queue",
        "R",
        "forbidden",
        lambda w: ("GET", "/reviews/queue", None),
    ),
    "POST /reviews/bulk-approve": (
        "review_queue",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/reviews/bulk-approve",
            {"dimension": "prices", "confidence_min": "0.90"},
        ),
    ),
    "POST /reviews/{dimension}/{id}/transition": (
        "review_transition",
        "U",
        "forbidden",
        lambda w: (
            "POST",
            f"/reviews/prices/{w['unknown']}/transition",
            {"to_state": "under_review"},
        ),
    ),
    # spec 015: the category read surface -- market-data read roles (all five).
    "GET /product-categories": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", "/product-categories", None),
    ),
    # spec 015 US12: products with their prices -- every member too.
    "GET /product-prices": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", f"/product-prices?company_id={w['unknown']}", None),
    ),
    "GET /products/{id}/price-history": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", f"/products/{w['unknown']}/price-history", None),
    ),
    # spec 015 US13: branches for every member; pictures added by editors.
    "GET /branches": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", f"/branches?company_id={w['unknown']}", None),
    ),
    # spec 015 US14: the dashboard -- analysis readers, so no Field Supervisor.
    "GET /market-summary": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: ("GET", "/market-summary?month=2026-12-01", None),
    ),
    "GET /price-changes": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: ("GET", "/price-changes?month=2026-12-01", None),
    ),
    "POST /store-images/upload": (
        "field_write",
        "C",
        "forbidden",
        lambda w: ("POST", "/store-images/upload", None),
    ),
}
# Spec 004: every market-data operation (`md.operations()`), the four spec-010
# reads (`GET /prices`, `/prices/{price_id}`, `/locations`,
# `/locations/{location_id}`) included, refused with require_role's `forbidden`;
# the campaign and promotion reads (spec 015 §4) with `role_not_permitted`.
for _op, (_area, _mop, _req) in md.matrix_requests().items():
    CELLS[_op] = (
        _area,
        _mop,
        "role_not_permitted" if _area == "analysis" else "forbidden",
        lambda w, r=_req: (r[0], r[1].format(**w), r[2]),
    )
