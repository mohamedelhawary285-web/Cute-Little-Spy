"""The words of the emails the API sends, in English and Arabic (spec 002 R8,
FR-017, FR-049; the designs approved in T035 and T084).

Plain functions, no template engine. In the html every value is escaped and
stands in a `<bdi>`, so a name in the other direction cannot turn the sentence
around. Email apps are not browsers: tables, inline styles, light colours only,
and nothing loaded from an address -- the logo travels inside the message
(`api.mail`), so opening an email tells nobody anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Literal

__all__ = ["LOGO_CONTENT_ID", "MailContent", "invitation_email", "ownership_email"]

#: The `cid:` name of the logo that `api.mail` attaches.
LOGO_CONTENT_ID = "lccs-logo"

#: Riyadh has no summer time, so its offset needs no time zone database.
_RIYADH = timezone(timedelta(hours=3))

_MONTHS = {
    "en": "January February March April May June July August September October"
    " November December".split(),
    "ar": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر"
    " نوفمبر ديسمبر".split(),
}

_ROLES = {
    "en": {
        "owner": "Owner",
        "admin": "Admin",
        "analyst": "Analyst",
        "viewer": "Viewer",
        "field_supervisor": "Field Supervisor",
    },
    "ar": {
        "owner": "مالك",
        "admin": "مسؤول",
        "analyst": "محلل",
        "viewer": "مشاهد",
        "field_supervisor": "مشرف ميداني",
    },
}

#: `{…}` is always a value, never markup.
_INVITATION = {
    "en": {
        "subject": "{tenant} invites you to LCCS",
        "title": "Join {tenant}",
        "sender": "{inviter} invited you to work with their team in LCCS.",
        "no_sender": "You are invited to work with the team in LCCS.",
        "team": "Team",
        "role": "Your role",
        "before": "Open it before",
        "button": "Open the invitation",
        "choice": "You choose there whether to join. If you are new, you also"
        " choose a password.",
        "only": "This invitation is only for {email}. If you did not expect it,"
        " ignore this email and nothing happens.",
        "copy": "If the button does not work, copy this address into your browser:",
    },
    "ar": {
        "subject": "تدعوك {tenant} إلى LCCS",
        "title": "انضم إلى {tenant}",
        "sender": "وصلتك دعوة من {inviter} للعمل مع الفريق في LCCS.",
        "no_sender": "وصلتك دعوة للعمل مع الفريق في LCCS.",
        "team": "الفريق",
        "role": "دورك",
        "before": "افتحها قبل",
        "button": "افتح الدعوة",
        "choice": "تقرر هناك إن كنت تريد الانضمام. وإذا لم يكن لديك حساب، فستختار"
        " كلمة مرور أيضًا.",
        "only": "هذه الدعوة مخصصة لـ {email} فقط. إذا لم تكن تتوقعها، فتجاهل هذه"
        " الرسالة ولن يحدث شيء.",
        "copy": "إذا لم يعمل الزر، فانسخ هذا العنوان إلى متصفحك:",
    },
}

#: One text for each reader. No link: it asks for nothing.
_OWNERSHIP = {
    "en": {
        "team": "Team",
        "owner": "New Owner",
        "when": "When",
        "new": {
            "title": "You are now the Owner of {tenant}",
            "intro": "{previous} handed ownership of the team to you in LCCS.",
            "effect": "You can now do everything in the team, including handing"
            " ownership on. {previous} is now an Admin.",
            "warning": "If you did not expect this, talk to {previous}.",
        },
        "previous": {
            "title": "{new} is now the Owner of {tenant}",
            "intro": "You handed ownership of the team to {new} in LCCS.",
            "effect": "You are now an Admin. You keep access to the team, but you"
            " can no longer hand ownership on.",
            "warning": "If you did not do this, talk to {new} at once.",
            "undo": "Only they can make you the Owner again.",
        },
    },
    "ar": {
        "team": "الفريق",
        "owner": "المالك الجديد",
        "when": "الوقت",
        "new": {
            "title": "أصبحت مالك {tenant}",
            "intro": "نقل إليك {previous} ملكية الفريق في LCCS.",
            "effect": "يمكنك الآن تنفيذ كل شيء في الفريق، بما في ذلك نقل الملكية."
            " أصبح دور {previous} الآن «مسؤول».",
            "warning": "إذا لم تكن تتوقع ذلك، فتحدث إلى {previous}.",
        },
        "previous": {
            "title": "أصبح {new} مالك {tenant}",
            "intro": "نقلت ملكية الفريق إلى {new} في LCCS.",
            "effect": "دورك الآن «مسؤول». يبقى وصولك إلى الفريق، لكن لم يعد"
            " بإمكانك نقل الملكية.",
            "warning": "إذا لم تفعل ذلك، فتحدث إلى {new} فورًا.",
            "undo": "لا يمكنك استعادة الملكية إلا عن طريق المالك الجديد.",
        },
    },
}


@dataclass(frozen=True, slots=True)
class MailContent:
    subject: str
    html: str
    text: str


def _riyadh_time(moment: datetime, locale: str) -> str:
    at = moment.astimezone(_RIYADH)
    day = f"{at.day} {_MONTHS[locale][at.month - 1]} {at.year}"
    if locale == "ar":
        return f"{day}، الساعة {at:%H:%M} بتوقيت الرياض"
    return f"{day}, {at:%H:%M} Riyadh time"


def _one_line(value: str) -> str:
    """No line break may end a header early or start another one."""
    return " ".join(value.split())


def _page(locale: str, title: str, body: str) -> str:
    direction, side = ("rtl", "right") if locale == "ar" else ("ltr", "left")
    return f"""<!doctype html>
<html lang="{locale}" dir="{direction}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{title}</title>
</head>
<body style="margin: 0; padding: 0; background: #FCF9F5; color-scheme: light">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background: #FCF9F5">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width: 600px">
<tr><td dir="{direction}" align="{side}" style="padding: 32px 24px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Tahoma, Arial, sans-serif; color: #2B2B2B; text-align: {side}">
<img src="cid:{LOGO_CONTENT_ID}" alt="LCCS" width="132" height="49" style="display: block; margin-bottom: 24px; border: 0">
{body}
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""


def _title(locale: str, text: str) -> str:
    height = "1.5" if locale == "ar" else "1.25"
    return (
        f'<h1 style="margin: 0 0 12px; font-size: 26px; line-height: {height};'
        f' font-weight: 600">{text}</h1>'
    )


def _paragraph(
    locale: str, text: str, style: str = "margin: 0 0 16px; font-size: 16px"
) -> str:
    height = "1.8" if locale == "ar" else "1.5"
    return f'<p style="{style}; line-height: {height}">{text}</p>'


def _facts(locale: str, facts: list[tuple[str, str]]) -> str:
    side = "right" if locale == "ar" else "left"
    cell = "padding: 6px 16px; font-size: 15px; line-height: 1.6"
    return "\n".join(
        [
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"'
            ' style="margin-bottom: 24px; padding: 8px 0; background: #D8CBCB;'
            f' border-radius: 12px; border-collapse: separate; text-align: {side}">',
            *(
                f'<tr><td width="30%" valign="top" style="{cell}; color: #5C505D">'
                f'{name}</td><td style="{cell}; font-weight: 600">{value}</td></tr>'
                for name, value in facts
            ),
            "</table>",
        ]
    )


def invitation_email(
    *,
    locale: str,
    tenant_name: str,
    inviter_name: str | None,
    role: str,
    email: str,
    link: str,
    expires_at: datetime,
) -> MailContent:
    """The invitation in the language the administrator chose (FR-017)."""
    words = _INVITATION[locale]
    values = {
        "tenant": _one_line(tenant_name),
        "inviter": _one_line(inviter_name or ""),
        "email": email,
    }
    marked = {
        "tenant": f"<bdi>{escape(values['tenant'])}</bdi>",
        "inviter": f"<bdi>{escape(values['inviter'])}</bdi>",
        "email": f'<bdi dir="ltr">{escape(email)}</bdi>',
    }
    intro = words["sender" if values["inviter"] else "no_sender"]
    role_name = _ROLES[locale][role]
    before = _riyadh_time(expires_at, locale)
    href = escape(link)
    side = "right" if locale == "ar" else "left"
    body = "\n".join(
        [
            _title(locale, words["title"].format(**marked)),
            _paragraph(
                locale, intro.format(**marked), "margin: 0 0 20px; font-size: 16px"
            ),
            _facts(
                locale,
                [
                    (words["team"], marked["tenant"]),
                    (words["role"], role_name),
                    (words["before"], before),
                ],
            ),
            '<table role="presentation" cellpadding="0" cellspacing="0"'
            ' style="margin-bottom: 24px"><tr>'
            '<td align="center" style="background: #5C505D; border-radius: 25px">'
            f'<a href="{href}" style="display: inline-block; padding: 13px 28px;'
            " font-size: 17px; font-weight: 600; color: #FCF9F5;"
            f' text-decoration: none">{words["button"]}</a></td></tr></table>',
            _paragraph(locale, words["choice"]),
            _paragraph(locale, words["only"].format(**marked)),
            _paragraph(
                locale,
                words["copy"],
                "margin: 0 0 4px; font-size: 14px; color: #5C505D",
            ),
            # Text to copy, not a second button: some apps break a long link.
            '<p dir="ltr" style="margin: 0; font-size: 14px; line-height: 1.5;'
            f' text-align: {side}; word-break: break-all">{href}</p>',
        ]
    )
    subject = words["subject"].format(**values)
    text = "\n\n".join(
        [
            words["title"].format(**values),
            intro.format(**values),
            f"{words['team']}: {values['tenant']}\n"
            f"{words['role']}: {role_name}\n"
            f"{words['before']}: {before}",
            f"{words['button']}:\n{link}",
            words["choice"],
            words["only"].format(**values),
        ]
    )
    return MailContent(
        subject=subject,
        html=_page(locale, escape(subject), body),
        text=f"{text}\n",
    )


def ownership_email(
    *,
    locale: str,
    reader: Literal["new", "previous"],
    tenant_name: str,
    new_owner: str,
    previous_owner: str,
    other_owner: bool,
    at: datetime,
) -> MailContent:
    """Ownership was handed over, told to one of the two people (FR-049).

    `other_owner`: the team has a third Owner, who could undo it too."""
    words, mine = _OWNERSHIP[locale], _OWNERSHIP[locale][reader]
    values = {
        "tenant": _one_line(tenant_name),
        "new": _one_line(new_owner),
        "previous": _one_line(previous_owner),
    }
    marked = {name: f"<bdi>{escape(value)}</bdi>" for name, value in values.items()}
    warning = mine["warning"]
    if "undo" in mine and not other_owner:
        warning = f"{warning} {mine['undo']}"
    when = _riyadh_time(at, locale)
    body = "\n".join(
        [
            _title(locale, mine["title"].format(**marked)),
            _paragraph(
                locale,
                mine["intro"].format(**marked),
                "margin: 0 0 20px; font-size: 16px",
            ),
            _facts(
                locale,
                [
                    (words["team"], marked["tenant"]),
                    (words["owner"], marked["new"]),
                    (words["when"], when),
                ],
            ),
            _paragraph(locale, mine["effect"].format(**marked)),
            _paragraph(locale, warning.format(**marked), "margin: 0; font-size: 16px"),
        ]
    )
    subject = mine["title"].format(**values)
    text = "\n\n".join(
        [
            subject,
            mine["intro"].format(**values),
            f"{words['team']}: {values['tenant']}\n"
            f"{words['owner']}: {values['new']}\n"
            f"{words['when']}: {when}",
            mine["effect"].format(**values),
            warning.format(**values),
        ]
    )
    return MailContent(
        subject=subject,
        html=_page(locale, escape(subject), body),
        text=f"{text}\n",
    )
