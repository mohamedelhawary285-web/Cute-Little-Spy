"""The words of the problem catalogue, and the language they are given in
(spec 001 T034, contracts/http-api.md §4).

`problems.py` decides which problem an answer carries; this module only says
it, in English or Arabic.
"""

from __future__ import annotations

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
    # spec 002
    "invitation_exists": "Invitation already exists",
    "already_member": "Already a member",
    "planned_regions_invalid": "Planned regions invalid",
    "name_required": "Name required",
    "password_refused": "Password refused",
    "invitation_email_mismatch": "Another email address",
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
        "invitation_exists": "This address already has an invitation.",
        "already_member": "This person is already a member of this workspace.",
        "planned_regions_invalid": "Check the chosen regions.",
        "name_required": "Enter your name to continue.",
        "password_refused": "This password is not safe to use. Choose another.",
        "invitation_email_mismatch": "This invitation was sent to another email address."
        " Enter that one.",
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
        "invitation_exists": "توجد دعوة لهذا العنوان بالفعل.",
        "already_member": "هذا الشخص عضو في مساحة العمل هذه بالفعل.",
        "planned_regions_invalid": "تحقّق من المناطق المختارة.",
        "name_required": "أدخل اسمك للمتابعة.",
        "password_refused": "كلمة المرور هذه غير آمنة. اختر كلمة أخرى.",
        "invitation_email_mismatch": "أُرسلت هذه الدعوة إلى عنوان بريد آخر."
        " أدخل ذلك العنوان.",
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
