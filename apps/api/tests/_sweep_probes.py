"""How the cross-tenant sweep aims each operation at another tenant.

Used by `test_cross_tenant_sweep.py`, which fails for a route without a probe.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any, Callable

import _market_data_fixtures as md
from PIL import Image

Req = tuple[str, str, dict[str, Any] | None]
Build = Callable[[dict[str, str]], Req]


@dataclass(frozen=True)
class Probe:
    """How to aim one operation at tenant B. `ids` builders receive either
    tenant B's identifiers or unknown ones; `plain` receives tenant A's."""

    plain: Build | None = None
    expect_own: str | None = None
    ids: tuple[Build, ...] = field(default_factory=tuple)
    headers: dict[str, str] = field(default_factory=dict)


def _r(method: str, url: str, body: dict[str, Any] | None = None) -> Build:
    """A request template; `{name}` in the url or a body string takes an id."""
    return lambda i: (
        method,
        url.format(**i),
        None
        if body is None
        else {k: v.format(**i) if isinstance(v, str) else v for k, v in body.items()},
    )


_AQ = "granularity=month&period_start=2026-12-01"
#: A real picture, so the upload reaches the row it must refuse.
_png = io.BytesIO()
Image.new("RGB", (1, 1)).save(_png, "PNG")
_PICTURE = _png.getvalue()
_REGION = {"name_en": "Swept", "name_ar": "Swept", "country": "SA"}

PROBES: dict[str, Probe] = {
    # /me needs no X-Tenant-Id; it is sent anyway and ignored.
    "GET /me": Probe(plain=_r("GET", "/me"), expect_own="tenant"),
    "PATCH /me": Probe(ids=(_r("PATCH", "/me", {"last_tenant_id": "{tenant}"}),)),
    "GET /tenant": Probe(plain=_r("GET", "/tenant"), expect_own="tenant"),
    "PATCH /tenant": Probe(
        plain=_r("PATCH", "/tenant", {"default_locale": "en"}), expect_own="tenant"
    ),
    "GET /members": Probe(plain=_r("GET", "/members?limit=200"), expect_own="member"),
    "PATCH /members/{user_id}": Probe(
        ids=(_r("PATCH", "/members/{member}", {"role": "viewer"}),)
    ),
    "DELETE /members/{user_id}": Probe(ids=(_r("DELETE", "/members/{member}"),)),
    "POST /members/transfer-ownership": Probe(
        ids=(_r("POST", "/members/transfer-ownership", {"to_user_id": "{member}"}),)
    ),
    "GET /regions": Probe(
        plain=_r("GET", "/regions?limit=200"),
        expect_own="region",
        ids=(_r("GET", "/regions?parent_region_id={region}"),),
    ),
    "POST /regions": Probe(
        ids=(_r("POST", "/regions", {**_REGION, "parent_region_id": "{region}"}),)
    ),
    "PATCH /regions/{id}": Probe(
        ids=(_r("PATCH", "/regions/{region}", {"name_en": "Swept"}),)
    ),
    "DELETE /regions/{id}": Probe(ids=(_r("DELETE", "/regions/{region}"),)),
    "GET /assignments": Probe(
        plain=_r("GET", "/assignments?limit=200"),
        expect_own="assignment",
        ids=(_r("GET", "/assignments?user_id={supervisor}"),),
    ),
    "POST /assignments": Probe(
        ids=(
            _r(
                "POST",
                "/assignments",
                {
                    "user_id": "{supervisor}",
                    "scope_type": "region",
                    "region_id": "{region}",
                },
            ),
        )
    ),
    "DELETE /assignments/{id}": Probe(ids=(_r("DELETE", "/assignments/{assignment}"),)),
    "GET /invitations": Probe(
        plain=_r("GET", "/invitations?limit=200"), expect_own="invitation"
    ),
    # Written out: `_r` fills in the top level of a body only.
    "POST /invitations": Probe(
        ids=(
            lambda i: (
                "POST",
                "/invitations",
                {
                    "email": "swept@sweep.example",
                    "role": "field_supervisor",
                    "pending_assignments": [
                        {"scope_type": "region", "region_id": i["region"]}
                    ],
                },
            ),
        )
    ),
    # The secret is the identifier: somebody else's answers like a made-up one.
    "POST /invitations/accept": Probe(
        ids=(_r("POST", "/invitations/accept", {"token": "{invitation_token}"}),)
    ),
    "POST /invitations/{id}/resend": Probe(
        ids=(_r("POST", "/invitations/{invitation}/resend"),)
    ),
    "DELETE /invitations/{id}": Probe(ids=(_r("DELETE", "/invitations/{invitation}"),)),
    "GET /audit-log": Probe(
        plain=_r("GET", "/audit-log?limit=200"),
        ids=(_r("GET", "/audit-log?entity_id={region}"),),
    ),
    # Market data (spec 004) and analysis (spec 010) share the route table.
    "GET /prices": Probe(
        plain=_r("GET", "/prices"),
        expect_own="price",
        ids=(_r("GET", "/prices?company_id={company}"),),
    ),
    "GET /prices/{price_id}": Probe(ids=(_r("GET", "/prices/{price}"),)),
    "GET /locations": Probe(
        plain=_r("GET", "/locations"),
        expect_own="location",
        ids=(
            _r("GET", "/locations?company_id={company}"),
            _r("GET", "/locations?region_id={region}"),
        ),
    ),
    "GET /locations/{location_id}": Probe(ids=(_r("GET", "/locations/{location}"),)),
    # spec 015: a read of the tenant's in-use product categories.
    "GET /product-categories": Probe(plain=_r("GET", "/product-categories")),
    "GET /product-prices": Probe(
        ids=(_r("GET", "/product-prices?company_id={company}"),)
    ),
    "GET /products/{id}/price-history": Probe(
        ids=(_r("GET", "/products/{product}/price-history"),)
    ),
    "GET /branches": Probe(ids=(_r("GET", "/branches?company_id={company}"),)),
    # Neither takes an id: each answers tenant A's own records only.
    "GET /market-summary": Probe(plain=_r("GET", "/market-summary?month=2026-12-01")),
    "GET /price-changes": Probe(plain=_r("GET", "/price-changes?month=2026-12-01")),
    "POST /store-images/upload": Probe(
        ids=tuple(
            _r(
                "POST",
                "/store-images/upload",
                {"file": _PICTURE, "alt_text": "x", key: hole},
            )
            for key, hole in (
                ("location_id", "{location}"),
                ("product_id", "{product}"),
            )
        )
    ),
    # Region is probed on the dashboard: /analysis/comparison refuses an
    # empty competitor set (422) before it ever looks at the region, so a
    # region probe there would test the competitor gate instead.
    "GET /analysis/comparison": Probe(
        ids=(_r("GET", f"/analysis/comparison?{_AQ}&competitor_ids={{company}}"),)
    ),
    "GET /analysis/dashboard/executive": Probe(
        ids=(
            _r(
                "GET", f"/analysis/dashboard/executive?{_AQ}&competitor_ids={{company}}"
            ),
            _r("GET", f"/analysis/dashboard/executive?{_AQ}&region_id={{region}}"),
        )
    ),
    # Spec 005: the review lifecycle. The queue and the bulk action carry
    # no identifier (the queue answers A's own pending rows -- none, in the
    # sweep's stock -- and the bulk body names a dimension, not a row);
    # the transition route is aimed at a tenant-B record like every other
    # item operation (B's stock price is approved, so the pair asked for
    # is refused as P0002 -- indistinguishable from an unknown id).
    "GET /reviews/queue": Probe(plain=_r("GET", "/reviews/queue?limit=200")),
    "POST /reviews/bulk-approve": Probe(
        plain=_r(
            "POST",
            "/reviews/bulk-approve",
            {"dimension": "prices", "confidence_min": "0.90"},
        )
    ),
    "POST /reviews/{dimension}/{id}/transition": Probe(
        ids=(
            _r(
                "POST",
                "/reviews/prices/{price}/transition",
                {"to_state": "under_review"},
            ),
        )
    ),
}
# Spec 004 market data: every operation from the contract tables. The four
# spec-010 entries above are kept as written (setdefault).
for _op, (_plain, _own, _ids, _hdr) in md.sweep_requests().items():
    PROBES.setdefault(
        _op,
        Probe(
            plain=_r(*_plain) if _plain else None,
            expect_own=_own,
            ids=tuple(_r(*x) for x in _ids),
            headers=_hdr,
        ),
    )
