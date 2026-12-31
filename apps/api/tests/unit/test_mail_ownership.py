"""The emails about an ownership transfer: their words (spec 002 T087; FR-049).

The words are those the product owner approved (checklists/design-approvals.md,
T084). Who gets one, and when, is in `integration/test_ownership.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from test_mail import LOCALES, _both, _Page, _states

from api import mail_texts

OWNERSHIP = {
    "en": {
        "new": (
            "You are now the Owner of Dune Coffee",
            "Noura handed ownership of the team to you in LCCS.",
            "You can now do everything in the team, including handing ownership on."
            " Noura is now an Admin.",
            "If you did not expect this, talk to Noura.",
        ),
        "previous": (
            "Faisal is now the Owner of Dune Coffee",
            "You handed ownership of the team to Faisal in LCCS.",
            "You are now an Admin. You keep access to the team, but you can no"
            " longer hand ownership on.",
            "If you did not do this, talk to Faisal at once.",
        ),
        "undo": "Only they can make you the Owner again.",
        "facts": {
            "Team": "Dune Coffee",
            "New Owner": "Faisal",
            "When": "30 December 2026, 12:05 Riyadh time",
        },
    },
    "ar": {
        "new": (
            "أصبحت مالك Dune Coffee",
            "نقل إليك Noura ملكية الفريق في LCCS.",
            "يمكنك الآن تنفيذ كل شيء في الفريق، بما في ذلك نقل الملكية. أصبح دور"
            " Noura الآن «مسؤول».",
            "إذا لم تكن تتوقع ذلك، فتحدث إلى Noura.",
        ),
        "previous": (
            "أصبح Faisal مالك Dune Coffee",
            "نقلت ملكية الفريق إلى Faisal في LCCS.",
            "دورك الآن «مسؤول». يبقى وصولك إلى الفريق، لكن لم يعد بإمكانك نقل"
            " الملكية.",
            "إذا لم تفعل ذلك، فتحدث إلى Faisal فورًا.",
        ),
        "undo": "لا يمكنك استعادة الملكية إلا عن طريق المالك الجديد.",
        "facts": {
            "الفريق": "Dune Coffee",
            "المالك الجديد": "Faisal",
            "الوقت": "30 ديسمبر 2026، الساعة 12:05 بتوقيت الرياض",
        },
    },
}


def _ownership(locale: str, reader: str, **changes) -> mail_texts.MailContent:
    values = {
        "locale": locale,
        "reader": reader,
        "tenant_name": "Dune Coffee",
        "new_owner": "Faisal",
        "previous_owner": "Noura",
        "other_owner": False,
        "at": datetime(2026, 12, 30, 9, 5, tzinfo=UTC),
        **changes,
    }
    return mail_texts.ownership_email(**values)


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("reader", ("new", "previous"))
def test_the_approved_words_about_ownership(locale, reader) -> None:
    words, content = OWNERSHIP[locale], _ownership(locale, reader)
    assert content.subject == words[reader][0]
    for part, text in _both(content).items():
        for sentence in words[reader]:
            assert sentence in text, part
        for label, value in words["facts"].items():
            assert _states(text, label, value), f"{part}: {label}"
        assert (words["undo"] in text) is (reader == "previous"), part
    # With another Owner the last sentence would be untrue.
    for text in _both(_ownership(locale, reader, other_owner=True)).values():
        assert words["undo"] not in text
        assert words[reader][3] in text


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("reader", ("new", "previous"))
def test_the_ownership_email_has_no_link_and_escapes_names(locale, reader) -> None:
    value = "<a href='https://evil.example'>{tenant}</a>\r\nBcc: x"
    shown = " ".join(value.split())
    content = _ownership(
        locale, reader, tenant_name=value, new_owner=value, previous_owner=value
    )
    page = _Page(content.html)
    assert page.values("href") == []
    assert page.values("src") == ["cid:lccs-logo"]
    assert shown in page.text and shown in content.text
    assert len(content.subject.splitlines()) == 1
    assert [t for t, _ in page.tags] == [
        t for t, _ in _Page(_ownership(locale, reader).html).tags
    ]
