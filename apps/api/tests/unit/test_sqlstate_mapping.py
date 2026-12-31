"""SQLSTATE -> problem slug by the constraints' REAL names (sql-interface §5).

The mapper once matched `*parent_region_id*` patterns that no constraint
carries, so a blocked region delete answered `company_in_use`. These cases
pin it to the names `pg_constraint` actually holds;
`tests/integration/test_constraint_names.py` proves the names still exist.
"""

from __future__ import annotations

import pytest

from api.problems import (
    DETAILS,
    PROBLEMS,
    TITLES,
    map_sqlstate,
    reason_for_sqlstate,
)


@pytest.mark.parametrize(
    ("constraint", "operation", "slug", "reason"),
    [
        ("regions_parent_fk", "DELETE", "region_in_use", None),
        ("user_assignments_region_fk", "DELETE", "region_in_use", None),
        ("products_tenant_company_fkey", "DELETE", "company_in_use", None),
        (
            "regions_parent_fk",
            "INSERT",
            "region_hierarchy_invalid",
            "cross_tenant_parent",
        ),
        (
            "regions_parent_fk",
            "UPDATE",
            "region_hierarchy_invalid",
            "cross_tenant_parent",
        ),
        ("user_assignments_region_fk", "INSERT", "cross_tenant_reference", None),
        ("something_else_fkey", "DELETE", "conflict", None),
    ],
)
def test_23503_maps_by_real_constraint_name(
    constraint, operation, slug, reason
) -> None:
    assert map_sqlstate("23503", constraint, operation) == slug
    assert reason_for_sqlstate("23503", constraint, operation) == reason


def test_region_errors_carry_their_reason() -> None:
    assert reason_for_sqlstate("P0006") == "cycle"
    assert reason_for_sqlstate("P0007") == "depth_exceeded"
    assert map_sqlstate("42501") == "forbidden"
    assert map_sqlstate("P0020") == "validation_failed"
    assert map_sqlstate("P0022") == "analysis_period_invalid"


@pytest.mark.parametrize(
    ("sqlstate", "constraint", "slug"),
    [
        # spec 015, contracts/sql-interface.md §4
        ("23514", "market_share_period_label_chk", "period_label_invalid"),
        ("23514", "campaigns_dates_chk", "date_range_invalid"),
        ("23514", "promotions_same_company_product_fk", "company_mismatch"),
        ("23503", "promotions_same_company_campaign_fk", "company_mismatch"),
        ("23514", "market_share_category_subject_chk", "category_requires_company"),
        ("23514", "store_images_subject_chk", "picture_subject_required"),
        ("23514", "store_images_taken_on_chk", "validation_failed"),
        ("23514", "store_images_alt_text_chk", "validation_failed"),
        # The category check is more specific than the generic subject one,
        # which keeps its own mapping.
        ("23514", "market_share_subject_chk", "market_share_subject_invalid"),
    ],
)
def test_015_constraint_names(sqlstate, constraint, slug) -> None:
    assert map_sqlstate(sqlstate, constraint, "INSERT") == slug


@pytest.mark.parametrize(
    ("sqlstate", "constraint", "slug", "status"),
    [
        # spec 002, contracts/sql-interface.md "Error codes"
        ("P0002", "", "invitation_invalid", 400),
        ("P0025", "", "name_required", 422),
        ("P0026", "", "already_member", 409),
        ("P0027", "", "planned_regions_invalid", 422),
        ("23505", "invitations_one_live_per_email", "invitation_exists", 409),
        # Another unique rule of the same table keeps the generic outcome.
        ("23505", "invitations_token_hash_key", "conflict", 409),
    ],
)
def test_002_invitation_errors(sqlstate, constraint, slug, status) -> None:
    assert map_sqlstate(sqlstate, constraint, "INSERT") == slug
    assert PROBLEMS[slug] == status
    assert reason_for_sqlstate(sqlstate, constraint, "INSERT") is None


def test_no_problem_is_about_sales() -> None:
    """D68: the product has no sales, so no error may mention them."""
    slugs = {
        *PROBLEMS,
        *TITLES,
        *(slug for texts in DETAILS.values() for slug in texts),
    }
    assert not [slug for slug in slugs if "sales" in slug]
