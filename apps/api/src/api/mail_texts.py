"""The words of the emails the API sends, in English and Arabic (spec 002 R8,
FR-017; the design approved in T035).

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

__all__ = ["LOGO_CONTENT_ID", "MailContent", "invitation_email"]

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
    height, title_height = ("1.8", "1.5") if locale == "ar" else ("1.5", "1.25")

    def paragraph(text: str, style: str = "margin: 0 0 16px; font-size: 16px") -> str:
        return f'<p style="{style}; line-height: {height}">{text}</p>'

    def fact(name: str, value: str) -> str:
        cell = "padding: 6px 16px; font-size: 15px; line-height: 1.6"
        return (
            f'<tr><td width="30%" valign="top" style="{cell}; color: #5C505D">{name}</td>'
            f'<td style="{cell}; font-weight: 600">{value}</td></tr>'
        )

    href = escape(link)
    side = "right" if locale == "ar" else "left"
    body = "\n".join(
        [
            f'<h1 style="margin: 0 0 12px; font-size: 26px; line-height: {title_height};'
            f' font-weight: 600">{words["title"].format(**marked)}</h1>',
            paragraph(intro.format(**marked), "margin: 0 0 20px; font-size: 16px"),
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"'
            ' style="margin-bottom: 24px; padding: 8px 0; background: #D8CBCB;'
            f' border-radius: 12px; border-collapse: separate; text-align: {side}">',
            fact(words["team"], marked["tenant"]),
            fact(words["role"], role_name),
            fact(words["before"], before),
            "</table>",
            '<table role="presentation" cellpadding="0" cellspacing="0"'
            ' style="margin-bottom: 24px"><tr>'
            '<td align="center" style="background: #5C505D; border-radius: 25px">'
            f'<a href="{href}" style="display: inline-block; padding: 13px 28px;'
            " font-size: 17px; font-weight: 600; color: #FCF9F5;"
            f' text-decoration: none">{words["button"]}</a></td></tr></table>',
            paragraph(words["choice"]),
            paragraph(words["only"].format(**marked)),
            paragraph(
                words["copy"], "margin: 0 0 4px; font-size: 14px; color: #5C505D"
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
