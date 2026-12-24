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

`detail` is localised through `Accept-Language` (`DETAILS`, below); it never
names another tenant, an address, a token or a raw database message — the
mapper only ever returns a slug and a status, so a database message cannot leak
through it, and every `detail` is a fixed catalogue string.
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
    "base_currency_moved": 409,
    "expected_base_currency_required": 422,
    # spec 010 — analysis routes (contracts/http-api.md §6)
    "comparison_too_many_competitors": 422,
    "comparison_no_competitors": 422,
    "analysis_granularity_invalid": 422,
    "analysis_period_invalid": 422,
    "role_not_permitted": 403,
    "not_a_member": 403,
    # spec 015 -- the R2 foundation (contracts/sql-interface.md §4)
    "period_label_invalid": 422,
    "date_range_invalid": 422,
    "company_mismatch": 422,
    "category_requires_company": 422,
    # spec 015 US13 -- pictures (contracts/http-api.md §6)
    "picture_subject_required": 422,
    "picture_type_unsupported": 415,
    "picture_too_large": 413,
}

# SQLSTATEs that identify their condition on their own: each code is raised by
# exactly one mechanism, so the mapping is direct (spec 001 §5 rows, plus the
# two spec 004 guard codes whose `constraint` field names the raising trigger).
SQLSTATE_SLUGS: dict[str, str] = {
    "28000": "unauthenticated",
    # A definer guard's caller refusal (e.g. an Admin re-roling an Owner).
    # RLS itself refuses by returning nothing, so this is never a row filter.
    "42501": "forbidden",
    "P0001": "last_owner_protected",
    "P0002": "invitation_invalid",
    "P0005": "platform_admin_conflict",
    "P0006": "region_hierarchy_invalid",  # reason: cycle
    "P0007": "region_hierarchy_invalid",  # reason: depth_exceeded
    "P0008": "assignment_role_invalid",
    # spec 004 §8 — raised by named triggers, unambiguous by code
    "P0009": "review_state_not_writable",
    "P0010": "provenance_method_not_yet_supported",
    # 0055: raised only by tg_fx_rates_expected_base (004 data-model §4.12)
    # spec 010 sql-interface §4: a date that does not begin the named period
    "P0022": "analysis_period_invalid",
    "P0023": "base_currency_moved",
    "P0024": "expected_base_currency_required",
    # 0023: `tenants.timezone` names no IANA zone -- bad input, not a fault.
    "P0020": "validation_failed",
}

# 23503/23505/23514 are shared by several conditions; resolved by constraint
# identity and operation context (spec 004 §8), with the spec 001 §5 fallback
# (`conflict`) preserved for anything unmapped.
_CONSTRAINT_SLUGS: tuple[tuple[str, str], ...] = (
    # spec 001 §5 — regions
    ("regions_parent_fk", "region_hierarchy_invalid"),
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


#: The RESTRICT parents a DELETE can be blocked by, by their REAL names
#: (checked against `pg_constraint`; an earlier version matched
#: `*parent_region_id*` patterns no constraint carries, so a blocked region
#: delete came back as `company_in_use`).
_DELETE_BLOCKED_BY = {
    "regions_parent_fk": "region_in_use",  # the region has children
    "user_assignments_region_fk": "region_in_use",  # assignments name it
    "promotions_tenant_region_fkey": "region_in_use",  # an offer names it
    "products_tenant_company_fkey": "company_in_use",  # the company has products
}

#: The composite (tenant_id, parent) key of the region tree.
_REGION_PARENT_FK = "regions_parent_fk"


def _slug_for_23503(constraint: str, operation: str) -> str:
    if operation == "DELETE":
        return _DELETE_BLOCKED_BY.get(constraint, "conflict")
    if constraint == _REGION_PARENT_FK:
        # The parent is not a region of the acting tenant (spec 001 §5).
        return "region_hierarchy_invalid"  # reason: cross_tenant_parent
    # spec 015: a product, branch or campaign that belongs to another company
    # (contracts/sql-interface.md §4 names `*_same_company_*` for both 23503 and
    # 23514 -- the FK and the CHECK forms of the same rule).
    if "_same_company_" in constraint:
        return "company_mismatch"
    # Any other composite child->parent FK crossed tenants on INSERT/UPDATE.
    return "cross_tenant_reference"


def reason_for_sqlstate(
    sqlstate: str, constraint: str = "", operation: str = ""
) -> str | None:
    """The closed `reason` a mapped problem carries, where spec 001 §5 names one."""
    if sqlstate == "P0006":
        return "cycle"
    if sqlstate == "P0007":
        return "depth_exceeded"
    if (
        sqlstate == "23503"
        and operation != "DELETE"
        and constraint == _REGION_PARENT_FK
    ):
        return "cross_tenant_parent"
    return None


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
        # spec 015 -- contracts/sql-interface.md §4. The category check is
        # tested before the generic `market_share_*_subject_chk` rule below,
        # which it would otherwise match.
        if constraint.endswith("_period_label_chk"):
            return "period_label_invalid"
        if constraint.endswith("_dates_chk"):
            return "date_range_invalid"
        if "_same_company_" in constraint:
            return "company_mismatch"
        if constraint == "store_images_subject_chk":
            return "picture_subject_required"
        if constraint == "market_share_category_subject_chk":
            return "category_requires_company"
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
    # spec 015
    "period_label_invalid": "Period label invalid",
    "date_range_invalid": "Date range invalid",
    "company_mismatch": "Company mismatch",
    "category_requires_company": "Category requires a company",
    "picture_subject_required": "Picture subject required",
    "picture_type_unsupported": "Picture type unsupported",
    "picture_too_large": "Picture too large",
}


#: The localised `detail`, per supported locale (spec 001 T028; the product's
#: two locales, en and ar). Fixed strings only -- no placeholder is ever filled
#: from a request, a row or an exception, which is what keeps another tenant,
#: an address, a token and a database message out of every body. A slug with
#: no entry falls back to its English title, then to the slug itself; the
#: catalogue test (`tests/unit/test_problems.py`) holds every slug to an entry
#: in both locales.
#:
#: The Arabic strings are first drafts awaiting a native-speaker review, the
#: same status the web app's `messages/ar.json` entries were added under.
DETAILS: dict[str, dict[str, str]] = {
    "en": {
        "unauthenticated": "Sign in to continue.",
        "tenant_header_missing": "Choose a workspace for this request.",
        "tenant_not_member": "You do not have access to this workspace.",
        "tenant_suspended": "This workspace is suspended.",
        "forbidden": "Your role does not allow this action.",
        "out_of_scope": "This is outside the regions assigned to you.",
        "not_found": "The requested item was not found.",
        "validation_failed": "Some fields are invalid.",
        "conflict": "This conflicts with the current state of the data.",
        "last_owner_protected": "A workspace must keep at least one owner.",
        "invitation_invalid": "This invitation is not valid.",
        "rate_limited": "Too many requests. Try again in a minute.",
        "redirect_not_allowed": "That redirect address is not allowed.",
        "payload_too_large": "The request is too large.",
        "internal_error": "Something went wrong. Try again later.",
        "region_hierarchy_invalid": "That region hierarchy is not valid.",
        "region_in_use": "This region is still in use.",
        "assignment_target_not_yet_supported": "That assignment target is not supported yet.",
        "assignment_role_invalid": "Only a field supervisor can hold an assignment.",
        "platform_admin_conflict": "A platform administrator cannot be a workspace member.",
        "self_approval_forbidden": "You cannot decide on a record you submitted or last edited.",
        "invalid_transition": "That review step is not allowed from the record's current state.",
        "review_state_not_writable": "The review state changes only through the review process.",
        "provenance_method_not_yet_supported": "That source method is not supported yet.",
        "market_share_subject_invalid": "The market share subject is not valid.",
        "own_company_exists": "This workspace already has its own company.",
        "cross_tenant_reference": "A referenced record was not found.",
        "company_in_use": "This company still has products.",
        "duplicate_sku": "A product with this SKU already exists.",
        "duplicate_fx_rate": "An exchange rate for this currency and date already exists.",
        "base_currency_moved": "The workspace's base currency has changed. Reload it and recompute the rate.",
        "expected_base_currency_required": "Name the base currency this rate was computed against.",
        "comparison_too_many_competitors": "Too many competitors are selected.",
        "comparison_no_competitors": "Select at least one competitor.",
        "analysis_granularity_invalid": "That time granularity is not valid.",
        "analysis_period_invalid": "That period start is not valid.",
        "role_not_permitted": "Your role cannot view this.",
        "not_a_member": "You do not have access to this workspace.",
        "period_label_invalid": "That period is not valid. Use YYYY, YYYY-Qn or YYYY-MM.",
        "date_range_invalid": "The end date is before the start date.",
        "company_mismatch": "That record belongs to another company.",
        "category_requires_company": "A segment share must name a company.",
        "picture_subject_required": "A picture belongs to one branch or one product.",
        "picture_type_unsupported": "This file is not a JPEG, PNG or WebP picture.",
        "picture_too_large": "The picture is too large. The limit is 10 MB.",
    },
    "ar": {
        "unauthenticated": "سجّل الدخول للمتابعة.",
        "tenant_header_missing": "اختر مساحة عمل لهذا الطلب.",
        "tenant_not_member": "ليست لديك صلاحية الوصول إلى مساحة العمل هذه.",
        "tenant_suspended": "مساحة العمل هذه موقوفة.",
        "forbidden": "لا يسمح دورك بهذا الإجراء.",
        "out_of_scope": "هذا خارج المناطق المسندة إليك.",
        "not_found": "العنصر المطلوب غير موجود.",
        "validation_failed": "بعض الحقول غير صالحة.",
        "conflict": "يتعارض هذا مع الحالة الحالية للبيانات.",
        "last_owner_protected": "يجب أن تحتفظ مساحة العمل بمالك واحد على الأقل.",
        "invitation_invalid": "هذه الدعوة غير صالحة.",
        "rate_limited": "طلبات كثيرة جدًا. حاول مرة أخرى بعد دقيقة.",
        "redirect_not_allowed": "عنوان إعادة التوجيه هذا غير مسموح به.",
        "payload_too_large": "الطلب كبير جدًا.",
        "internal_error": "حدث خطأ ما. حاول مرة أخرى لاحقًا.",
        "region_hierarchy_invalid": "التسلسل الهرمي لهذه المنطقة غير صالح.",
        "region_in_use": "هذه المنطقة لا تزال قيد الاستخدام.",
        "assignment_target_not_yet_supported": "هدف الإسناد هذا غير مدعوم بعد.",
        "assignment_role_invalid": "لا يُسند إلا إلى مشرف ميداني.",
        "platform_admin_conflict": "لا يمكن لمسؤول المنصة أن يكون عضوًا في مساحة عمل.",
        "self_approval_forbidden": "لا يمكنك البت في سجل قدّمته أو كنت آخر من عدّله.",
        "invalid_transition": "خطوة المراجعة هذه غير مسموح بها من الحالة الحالية للسجل.",
        "review_state_not_writable": "لا تتغير حالة المراجعة إلا عبر عملية المراجعة.",
        "provenance_method_not_yet_supported": "طريقة المصدر هذه غير مدعومة بعد.",
        "market_share_subject_invalid": "موضوع الحصة السوقية غير صالح.",
        "own_company_exists": "لمساحة العمل هذه شركتها الخاصة بالفعل.",
        "cross_tenant_reference": "لم يُعثر على سجل مرجعي.",
        "company_in_use": "لا تزال لهذه الشركة منتجات.",
        "duplicate_sku": "يوجد منتج بهذا الرمز بالفعل.",
        "duplicate_fx_rate": "يوجد سعر صرف لهذه العملة وهذا التاريخ بالفعل.",
        "base_currency_moved": "تغيّرت العملة الأساسية لمساحة العمل. أعد تحميلها ثم أعد حساب السعر.",
        "expected_base_currency_required": "حدّد العملة الأساسية التي حُسب هذا السعر على أساسها.",
        "comparison_too_many_competitors": "تم اختيار عدد كبير جدًا من المنافسين.",
        "comparison_no_competitors": "اختر منافسًا واحدًا على الأقل.",
        "analysis_granularity_invalid": "الدقة الزمنية هذه غير صالحة.",
        "analysis_period_invalid": "بداية الفترة هذه غير صالحة.",
        "role_not_permitted": "لا يسمح دورك بعرض هذا.",
        "not_a_member": "ليست لديك صلاحية الوصول إلى مساحة العمل هذه.",
        "period_label_invalid": "هذه الفترة غير صالحة. استخدم YYYY أو YYYY-Qn أو YYYY-MM.",
        "date_range_invalid": "تاريخ النهاية قبل تاريخ البداية.",
        "company_mismatch": "هذا السجل ينتمي إلى شركة أخرى.",
        "category_requires_company": "يجب أن تحدد حصة القطاع شركةً.",
        "picture_subject_required": "تنتمي الصورة إلى فرع واحد أو منتج واحد.",
        "picture_type_unsupported": "هذا الملف ليس صورة بصيغة JPEG أو PNG أو WebP.",
        "picture_too_large": "الصورة كبيرة جدًا. الحد الأقصى 10 ميغابايت.",
    },
}

DEFAULT_LOCALE = "en"


def negotiate_locale(accept_language: str | None) -> str:
    """The supported locale an `Accept-Language` header prefers; `en` otherwise.

    RFC 9110 §12.5.4: comma-separated ranges, each with an optional `q`. The
    highest-q range whose primary subtag is supported wins; ties keep header
    order; `q=0` means "not acceptable". A malformed header degrades to the
    default rather than failing the request -- the header chooses a message
    language and is never an authorization input (contract §1), so nothing
    about it can turn a response into an error.
    """
    if not accept_language:
        return DEFAULT_LOCALE
    best, best_q = DEFAULT_LOCALE, -1.0
    for part in accept_language[:500].split(","):
        tag, _, params = part.strip().partition(";")
        q = 1.0
        # The parameter NAME is case-insensitive (RFC 9110 §12.4.2): `Q=0`
        # excludes a language exactly as `q=0` does.
        params = params.strip().lower()
        if params.startswith("q="):
            try:
                q = float(params[2:])
            except ValueError:
                continue
        primary = tag.strip().lower().split("-", 1)[0]
        if primary in DETAILS and q > 0 and q > best_q:
            best, best_q = primary, q
    return best


def localised_detail(slug: str, locale: str) -> str:
    """The `detail` string for `slug` in `locale`, with the documented fallbacks."""
    return DETAILS.get(locale, {}).get(slug) or DETAILS[DEFAULT_LOCALE].get(
        slug, TITLES.get(slug, slug)
    )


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
        locale: str = DEFAULT_LOCALE,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(status_code=status)
        self.slug = slug
        self.instance = instance
        self.errors = errors
        self.reason = reason
        self.locale = locale if locale in DETAILS else DEFAULT_LOCALE
        self.retry_after = retry_after

    def headers_out(self) -> dict[str, str]:
        """`Content-Language` names the body's language; `Vary` keeps a cache
        from serving one language's problem to a caller who asked for another."""
        out = {"Content-Language": self.locale, "Vary": "Accept-Language"}
        if self.retry_after is not None:
            # RFC 9110 §10.2.3, delay-seconds. `rate_limited` carries it (spec
            # 001 http-api §2.2), and it is the ONLY varying part of that body.
            out["Retry-After"] = str(max(1, int(self.retry_after)))
        return out

    def body(self) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "type": f"/problems/{self.slug}",
            "title": TITLES.get(self.slug, self.slug.replace("_", " ").title()),
            "status": self.status_code,
            "detail": localised_detail(self.slug, self.locale),
            "instance": self.instance,
        }
        if self.errors is not None:
            doc["errors"] = self.errors
        elif self.slug == "validation_failed":
            # spec 001 http-api §4: `validation_failed` carries `errors[]`.
            # An empty list is the honest "no field-level detail", never an
            # absent key the published ValidationProblem does not allow.
            doc["errors"] = []
        if self.reason is not None:
            doc["reason"] = self.reason
        return doc


def not_implemented(request: Request) -> Any:
    """`501` for an operation declared with `contract(..., implemented=False)`.

    RFC 9457's `about:blank` type, whose title is the HTTP reason phrase: the
    frozen catalogue gains no slug for "a later spec owns this", and a client
    branches on the status alone.
    """
    from fastapi.responses import JSONResponse

    return JSONResponse(
        {
            "type": "about:blank",
            "title": "Not Implemented",
            "status": 501,
            "instance": getattr(request.state, "request_id", "unknown"),
        },
        status_code=501,
        media_type="application/problem+json",
    )


def problem(
    request: Request,
    slug: str,
    *,
    errors: list[dict[str, Any]] | None = None,
    reason: str | None = None,
    retry_after: int | None = None,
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
        retry_after=retry_after,
        # getattr, like `instance` above: a problem must render even
        # for a request object that carries no headers.
        locale=negotiate_locale(
            (getattr(request, "headers", None) or {}).get("accept-language")
        ),
    )
