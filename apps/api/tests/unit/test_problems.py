"""The problem catalogue's localisation (spec 001 T028, contract §4).

`detail` is chosen by `Accept-Language` and is a fixed catalogue string: it can
never carry another tenant, an address, a token or a database message, because
nothing from a request or a row is ever interpolated into it.
"""

from __future__ import annotations

import re

import pytest

from api.problems import (
    DEFAULT_LOCALE,
    DETAILS,
    PROBLEMS,
    TITLES,
    ProblemException,
    localised_detail,
    negotiate_locale,
)

ARABIC = re.compile(r"[؀-ۿ]")


@pytest.mark.parametrize("locale", sorted(DETAILS))
def test_every_slug_has_a_detail_in_every_locale(locale: str) -> None:
    missing = sorted(set(PROBLEMS) - set(DETAILS[locale]))
    assert not missing, f"{locale} has no detail for {missing}"
    extra = sorted(set(DETAILS[locale]) - set(PROBLEMS))
    assert not extra, f"{locale} details slugs outside the catalogue: {extra}"


def test_the_two_product_locales_are_supported() -> None:
    assert set(DETAILS) == {"en", "ar"}
    assert DEFAULT_LOCALE == "en"


@pytest.mark.parametrize("locale", sorted(DETAILS))
def test_no_detail_is_a_template(locale: str) -> None:
    """No placeholder means nothing from a request can ever be formatted in."""
    for slug, text in DETAILS[locale].items():
        assert not re.search(
            r"[{}%]", text
        ), f"{locale}/{slug} looks like a template: {text!r}"
        assert text.strip() == text and text, f"{locale}/{slug} is empty or padded"


def test_arabic_details_are_arabic() -> None:
    for slug, text in DETAILS["ar"].items():
        assert ARABIC.search(text), f"ar/{slug} holds no Arabic: {text!r}"


@pytest.mark.parametrize(
    ("slug", "title", "english"),
    [
        (
            "invitation_exists",
            "Invitation already exists",
            "This address already has an invitation.",
        ),
        (
            "already_member",
            "Already a member",
            "This person is already a member of this workspace.",
        ),
        (
            "planned_regions_invalid",
            "Planned regions invalid",
            "Check the chosen regions.",
        ),
        ("name_required", "Name required", "Enter your name to continue."),
        (
            "invitation_email_mismatch",
            "Another email address",
            "This invitation was sent to another email address. Enter that one.",
        ),
        (
            "password_refused",
            "Password refused",
            "This password is not safe to use. Choose another.",
        ),
    ],
)
def test_002_invitation_texts(slug: str, title: str, english: str) -> None:
    """Spec 002: fixed words, so no answer can name an address or a tenant."""
    assert TITLES[slug] == title
    assert localised_detail(slug, "en") == english
    # Not the English fallback.
    assert ARABIC.search(localised_detail(slug, "ar"))


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "en"),
        ("", "en"),
        ("ar", "ar"),
        ("ar-SA", "ar"),
        ("AR-sa,en;q=0.5", "ar"),
        ("en-GB,ar;q=0.9", "en"),
        ("fr-FR,ar;q=0.8,en;q=0.7", "ar"),
        ("fr, de", "en"),
        ("ar;q=0", "en"),
        ("ar;Q=0,en;q=0.5", "en"),
        ("ar;Q=0.9,en;q=0.5", "ar"),
        ("ar;q=0.4,en;q=0.6", "en"),
        ("ar;q=banana,en", "en"),
        ("*", "en"),
        (";;;,,,", "en"),
    ],
)
def test_negotiate_locale(header: str | None, expected: str) -> None:
    assert negotiate_locale(header) == expected


def test_a_huge_header_is_bounded_not_failed() -> None:
    assert negotiate_locale("x," * 100_000 + "ar") == "en"


def test_the_body_uses_the_negotiated_locale() -> None:
    exc = ProblemException("tenant_suspended", status=423, instance="r1", locale="ar")
    body = exc.body()
    assert body["detail"] == DETAILS["ar"]["tenant_suspended"]
    # `title` identifies the problem type for a developer and stays stable.
    assert body["title"] == "Tenant suspended"
    assert exc.headers_out() == {"Content-Language": "ar", "Vary": "Accept-Language"}


def test_an_unsupported_locale_falls_back_to_english() -> None:
    exc = ProblemException("not_found", status=404, instance="r1", locale="xx")
    assert exc.locale == "en"
    assert exc.body()["detail"] == DETAILS["en"]["not_found"]


def test_an_uncatalogued_slug_still_renders() -> None:
    assert localised_detail("no_such_slug", "ar") == "no_such_slug"
