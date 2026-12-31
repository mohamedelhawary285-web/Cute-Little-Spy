"""The invitation email: its words and its delivery (spec 002 T039;
research.md R4 and R8, FR-017, FR-021, FR-023).

`api.mail_texts` writes the message and `api.mail` hands it to the email
service. No database here: what happens to the invitation's row afterwards is
in `integration/test_invitations_list.py`. The words are those the product
owner approved (checklists/design-approvals.md, T035).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta, timezone
from html.parser import HTMLParser

import httpx
import pytest
from starlette.requests import Request

from api import mail, mail_texts

TOKEN = "s3cret-Link_token-that-stays-in-the-email-0123"
KEY = "re_unit_key_that_must_not_leak"
SENDER = "LCCS <no-reply@web.example>"
LINK = f"https://web.example/en/invite/accept#token={TOKEN}"
TO = "omar@invited.example"

WORDS = {
    "en": {
        "tenant": "Dune Coffee",
        "inviter": "Noura Al-Harbi",
        "subject": "Dune Coffee invites you to LCCS",
        "heading": "Join Dune Coffee",
        "invited": "Noura Al-Harbi invited you to work with their team in LCCS.",
        "nameless": "You are invited to work with the team in LCCS.",
        "facts": {
            "Team": "Dune Coffee",
            "Your role": "Field Supervisor",
            "Open it before": "3 January 2027, 10:00 Riyadh time",
        },
        "button": "Open the invitation",
        "notes": [
            "You choose there whether to join. If you are new, you also choose"
            " a password.",
            f"This invitation is only for {TO}. If you did not expect it, ignore"
            " this email and nothing happens.",
        ],
        "copy": "If the button does not work, copy this address into your browser:",
        "roles": {
            "owner": "Owner",
            "admin": "Admin",
            "analyst": "Analyst",
            "viewer": "Viewer",
            "field_supervisor": "Field Supervisor",
        },
        "role": "Your role",
        "date": "{day} {month} {year}, {time} Riyadh time",
        "months": "January February March April May June July August September"
        " October November December",
    },
    "ar": {
        "tenant": "قهوة الكثبان",
        "inviter": "نورة الحربي",
        "subject": "تدعوك قهوة الكثبان إلى LCCS",
        "heading": "انضم إلى قهوة الكثبان",
        "invited": "وصلتك دعوة من نورة الحربي للعمل مع الفريق في LCCS.",
        "nameless": "وصلتك دعوة للعمل مع الفريق في LCCS.",
        "facts": {
            "الفريق": "قهوة الكثبان",
            "دورك": "مشرف ميداني",
            "افتحها قبل": "3 يناير 2027، الساعة 10:00 بتوقيت الرياض",
        },
        "button": "افتح الدعوة",
        "notes": [
            "تقرر هناك إن كنت تريد الانضمام. وإذا لم يكن لديك حساب، فستختار كلمة"
            " مرور أيضًا.",
            f"هذه الدعوة مخصصة لـ {TO} فقط. إذا لم تكن تتوقعها، فتجاهل هذه الرسالة"
            " ولن يحدث شيء.",
        ],
        "copy": "إذا لم يعمل الزر، فانسخ هذا العنوان إلى متصفحك:",
        "roles": {
            "owner": "مالك",
            "admin": "مسؤول",
            "analyst": "محلل",
            "viewer": "مشاهد",
            "field_supervisor": "مشرف ميداني",
        },
        "role": "دورك",
        "date": "{day} {month} {year}، الساعة {time} بتوقيت الرياض",
        "months": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر"
        " نوفمبر ديسمبر",
    },
}
LOCALES = tuple(WORDS)


class _Page(HTMLParser):
    """What a reader sees of an html email, and the tags it is made of."""

    INLINE = {"a", "b", "bdi", "bdo", "em", "i", "span", "strong"}
    UNSEEN = {"head", "style", "title"}

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self._parts: list[str] = []
        self._unseen = 0
        self.feed(html)
        self.close()
        self.text = _plain("".join(self._parts))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self._unseen += tag in self.UNSEEN
        if tag not in self.INLINE:
            self._parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self._parts.append(" ")

    def handle_endtag(self, tag):
        self._unseen -= tag in self.UNSEEN
        if tag not in self.INLINE:
            self._parts.append(" ")

    def handle_data(self, data):
        if not self._unseen:
            self._parts.append(data)

    def values(self, attribute: str) -> list[str]:
        return [a[attribute] for _, a in self.tags if a.get(attribute)]


def _plain(text: str) -> str:
    """One line, without the invisible marks that keep mixed scripts in order."""
    return " ".join(re.sub("[\u200e\u200f\u2066-\u2069]", "", text).split())


def _email(locale: str = "en", **changes) -> mail_texts.MailContent:
    values = {
        "locale": locale,
        "tenant_name": WORDS[locale]["tenant"],
        "inviter_name": WORDS[locale]["inviter"],
        "role": "field_supervisor",
        "email": TO,
        "link": LINK.replace("/en/", f"/{locale}/"),
        "expires_at": datetime(2027, 1, 3, 7, 0, tzinfo=UTC),
        **changes,
    }
    return mail_texts.invitation_email(**values)


def _both(content: mail_texts.MailContent) -> dict[str, str]:
    return {"html": _Page(content.html).text, "text": _plain(content.text)}


def _states(text: str, label: str, value: str) -> bool:
    return bool(re.search(rf"{re.escape(label)}\s*:?\s*{re.escape(value)}", text))


# ---------------------------------------------------------------------------
# The words
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("locale", LOCALES)
def test_the_approved_words(locale) -> None:
    words, content = WORDS[locale], _email(locale)
    assert content.subject == words["subject"]
    for part, text in _both(content).items():
        for sentence in (words["invited"], *words["notes"]):
            assert sentence in text, part
        for label, value in words["facts"].items():
            assert _states(text, label, value), f"{part}: {label}"
    page = _Page(content.html).text
    assert words["heading"] in page and words["button"] in page
    assert words["copy"] in page


@pytest.mark.parametrize("locale", LOCALES)
def test_language_and_direction(locale) -> None:
    html = _email(locale).html
    tag, attributes = _Page(html).tags[0]
    assert tag == "html"
    assert attributes["lang"] == locale
    assert attributes["dir"] == {"en": "ltr", "ar": "rtl"}[locale]


@pytest.mark.parametrize("locale", LOCALES)
def test_without_a_known_sender(locale) -> None:
    for part, text in _both(_email(locale, inviter_name=None)).items():
        assert WORDS[locale]["nameless"] in text, part
        assert "None" not in text, part


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("role", WORDS["en"]["roles"])
def test_every_role_has_its_word(locale, role) -> None:
    words = WORDS[locale]
    for part, text in _both(_email(locale, role=role)).items():
        assert _states(text, words["role"], words["roles"][role]), part
        assert "field_supervisor" not in text, part


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize(
    ("moment", "day", "month", "year", "time"),
    [
        (datetime(2027, 1, 2, 20, 59, tzinfo=UTC), 2, 1, 2027, "23:59"),
        (datetime(2027, 1, 2, 21, 0, tzinfo=UTC), 3, 1, 2027, "00:00"),
        (datetime(2026, 12, 31, 22, 5, tzinfo=UTC), 1, 1, 2027, "01:05"),
        # The same rule when the time does not arrive in UTC.
        (
            datetime(2027, 1, 2, 20, 0, tzinfo=timezone(timedelta(hours=-5))),
            3,
            1,
            2027,
            "04:00",
        ),
        *(
            (datetime(2027, n, 15, 6, 30, tzinfo=UTC), 15, n, 2027, "09:30")
            for n in range(1, 13)
        ),
    ],
)
def test_the_last_moment_in_riyadh_time(locale, moment, day, month, year, time) -> None:
    words = WORDS[locale]
    shown = words["date"].format(
        day=day, month=words["months"].split()[month - 1], year=year, time=time
    )
    (label,) = [k for k, v in words["facts"].items() if "2027" in v]
    for part, text in _both(_email(locale, expires_at=moment)).items():
        assert _states(text, label, shown), part


# ---------------------------------------------------------------------------
# Values that people typed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("field", ("tenant_name", "inviter_name", "email"))
def test_values_are_escaped_in_html_and_left_alone_in_text(locale, field) -> None:
    value = '<script>alert("1")</script><img src=\'x\'>&amp;&"Sons"@x.example'
    content = _email(locale, **{field: value})
    page = _Page(content.html)
    # Shown as typed: escaped once, not twice, and never read as a tag.
    assert value in page.text
    assert value in _plain(content.text)
    assert "<script" not in content.html.lower() and "<img src='x'" not in content.html
    clean = [tag for tag, _ in _Page(_email(locale).html).tags]
    assert [tag for tag, _ in page.tags] == clean
    if field == "tenant_name":
        assert value in content.subject, "a subject is not html"


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize(
    "ending", ("\r\n", "\n", "\r", "\x0b", "\x0c", "\x85", "\u2028", "\u2029")
)
def test_a_name_cannot_break_the_subject(locale, ending) -> None:
    subject = _email(locale, tenant_name=f"Dune{ending}Bcc: all@evil.example").subject
    assert len(subject.splitlines()) == 1
    assert "Dune" in subject and "LCCS" in subject


# ---------------------------------------------------------------------------
# The link
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("locale", LOCALES)
def test_the_secret_is_behind_the_hash_sign(monkeypatch, locale) -> None:
    """A browser never sends that part of an address to a server (R4)."""
    monkeypatch.setenv("WEB_BASE_URL", "https://web.example")
    link = mail.invitation_link(locale, TOKEN)
    assert link == f"https://web.example/{locale}/invite/accept#token={TOKEN}"
    content = _email(locale, link=link)
    page = _Page(content.html)
    assert set(page.values("href")) == {link}
    assert page.text.count(link) == 1, "once as text to copy"
    assert link in content.text
    for part in (content.html, content.text):
        assert part.count("token=") == part.count("#token=") > 0
    assert TOKEN not in content.subject


@pytest.mark.parametrize("locale", LOCALES)
def test_the_html_asks_no_other_site_for_anything(locale) -> None:
    content = _email(locale)
    page = _Page(content.html)
    loading = {"script", "link", "iframe", "object", "embed", "video", "audio", "form"}
    assert not loading & {tag for tag, _ in page.tags}
    # The logo travels inside the message (`test_what_is_posted`).
    (logo,) = [attributes for tag, attributes in page.tags if tag == "img"]
    assert (logo["src"], logo["alt"]) == ("cid:lccs-logo", "LCCS")
    assert page.values("src") == ["cid:lccs-logo"]
    for attribute in ("srcset", "background", "poster"):
        assert page.values(attribute) == [], attribute
    assert "url(" not in content.html
    assert "@import" not in content.html and "@font-face" not in content.html
    addresses = set(re.findall(r"(?:https?:)?//[^\s\"'<>)]+", content.html))
    addresses = {a for a in addresses if "//www.w3.org/" not in a}
    assert addresses == {LINK.replace("/en/", f"/{locale}/")}


# ---------------------------------------------------------------------------
# Handing it over
# ---------------------------------------------------------------------------

CONTENT = mail_texts.MailContent(subject="Hello", html="<p>قهوة</p>", text="قهوة")


class _Service:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.answer = lambda request: httpx.Response(200, json={"id": "1"})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer(request)


@pytest.fixture
def service(monkeypatch) -> _Service:
    answering = _Service()
    monkeypatch.setattr(mail, "transport", httpx.MockTransport(answering))
    monkeypatch.setenv("RESEND_API_KEY", KEY)
    monkeypatch.setenv("MAIL_FROM", SENDER)
    monkeypatch.setenv("WEB_BASE_URL", "https://web.example")
    monkeypatch.delenv("MAIL_API_URL", raising=False)
    return answering


async def test_what_is_posted(service, monkeypatch) -> None:
    assert await mail.send(TO, CONTENT) is True
    monkeypatch.setenv("MAIL_API_URL", "http://mail.test/emails")
    assert await mail.send(TO, CONTENT) is True
    first, second = service.requests
    assert str(first.url) == "https://api.resend.com/emails"
    assert str(second.url) == "http://mail.test/emails"
    assert first.method == "POST"
    assert first.headers["Authorization"] == f"Bearer {KEY}"
    assert first.headers["Content-Type"].startswith("application/json")
    posted = json.loads(first.content)
    (logo,) = posted.pop("attachments")
    picture = base64.b64decode(logo.pop("content"), validate=True)
    assert picture.startswith(b"\x89PNG\r\n\x1a\n")
    assert logo == {
        "filename": "lccs.png",
        "content_id": "lccs-logo",
        "content_type": "image/png",
    }
    assert posted == {
        "from": SENDER,
        "to": [TO],
        "subject": "Hello",
        "html": "<p>قهوة</p>",
        "text": "قهوة",
    }


@pytest.mark.parametrize("missing", ("RESEND_API_KEY", "MAIL_FROM", "WEB_BASE_URL"))
@pytest.mark.parametrize("empty", (False, True))
async def test_without_a_setting_nothing_is_posted(
    service, monkeypatch, missing, empty
) -> None:
    if empty:
        monkeypatch.setenv(missing, "")
    else:
        monkeypatch.delenv(missing)
    assert await mail.send(TO, CONTENT) is False
    assert service.requests == []


@pytest.mark.parametrize(
    ("status", "sent"),
    [(200, True), (201, True), (202, True)]
    + [(s, False) for s in (304, 400, 401, 403, 422, 429, 500, 503)],
)
async def test_only_a_2xx_answer_counts_as_sent(service, status, sent) -> None:
    service.answer = lambda request: httpx.Response(status)
    assert await mail.send(TO, CONTENT) is sent


@pytest.mark.parametrize("status", (301, 302, 303, 307, 308))
async def test_a_redirect_does_not_carry_the_key_away(service, status) -> None:
    service.answer = lambda request: httpx.Response(
        status, headers={"Location": "https://elsewhere.example/emails"}
    )
    assert await mail.send(TO, CONTENT) is False
    assert len(service.requests) == 1


FAULTS = (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout, httpx.ReadError)


@pytest.mark.parametrize("fault", FAULTS)
async def test_a_dropped_connection_is_an_answer_not_an_error(service, fault) -> None:
    def drop(request):
        raise fault("dropped", request=request)

    service.answer = drop
    assert await mail.send(TO, CONTENT) is False


async def test_a_silent_service_is_given_up_on(service, monkeypatch) -> None:
    """A real connection that is accepted and never answered."""
    assert mail.TIMEOUT_SECONDS == 10.0
    asked, let_go = asyncio.Event(), asyncio.Event()

    async def never_answer(reader, writer):
        asked.set()
        await let_go.wait()
        writer.close()

    server = await asyncio.start_server(never_answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    monkeypatch.setattr(mail, "transport", None)
    monkeypatch.setattr(mail, "TIMEOUT_SECONDS", 1.5)
    monkeypatch.setenv("MAIL_API_URL", f"http://127.0.0.1:{port}/emails")
    try:
        async with asyncio.timeout(5):
            assert await mail.send(TO, CONTENT) is False
        assert asked.is_set()
    finally:
        let_go.set()
        server.close()


# ---------------------------------------------------------------------------
# After the commit only, and nothing secret on the way (FR-023)
# ---------------------------------------------------------------------------


def _invitation() -> mail.InvitationMail:
    return mail.InvitationMail(
        invitation_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        to=TO,
        locale="en",
        tenant_name="Dune Coffee",
        inviter_name="Noura Al-Harbi",
        role="viewer",
        expires_at=datetime(2027, 1, 3, 7, 0, tzinfo=UTC),
        token=TOKEN,
    )


def _request() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/", "headers": []})


async def test_an_invitation_that_was_not_committed_is_not_sent(service) -> None:
    mail.note_invitation(_request(), _invitation())
    await mail.drain()
    # A commit of another request does not send it either.
    mail.dispatch(_request())
    await mail.drain()
    assert service.requests == []


def test_the_note_does_not_show_its_secret() -> None:
    shown = f"{_invitation()!r} {_invitation()}"
    assert TOKEN not in shown and "#token=" not in shown


def test_the_note_does_not_show_the_address() -> None:
    assert TO not in repr(_invitation())


async def test_nothing_secret_is_logged(service, caplog, monkeypatch) -> None:
    caplog.set_level(logging.DEBUG)
    content = _email()

    def echo(request):
        raise httpx.ConnectError(f"{request.headers} {request.content!r}")

    answers = (
        lambda request: httpx.Response(200, content=request.content),
        lambda request: httpx.Response(422, content=request.content),
        lambda request: httpx.Response(302, headers={"Location": LINK}),
        echo,
    )
    for answer in answers:
        service.answer = answer
        await mail.send(TO, content)
    monkeypatch.delenv("RESEND_API_KEY")
    await mail.send(TO, content)
    assert len(service.requests) == len(answers)
    logged = caplog.text + " ".join(str(vars(r)) for r in caplog.records)
    for secret in (TOKEN, KEY, LINK, TO):
        assert secret not in logged
