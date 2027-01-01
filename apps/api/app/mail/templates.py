"""E-mail texts in Bulgarian and English; values typed by people are escaped before they reach HTML.

Every template takes the reader's language (users.language). Anything else falls back to Bulgarian.
"""

from html import escape

from app.mail.service import OutgoingMail

LANGUAGES = ("bg", "en")


def _pick(lang: str | None) -> str:
    return lang if lang in LANGUAGES else "bg"


def _layout(lang: str, title: str, body_html: str) -> str:
    return f"""<!doctype html>
<html lang="{lang}">
  <body style="margin:0;padding:24px;background:#f0f5fa;font-family:'Sofia Sans',sans-serif;color:#182b36">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:22px;padding:24px">
      <p style="margin:0 0 16px;font-size:20px;font-weight:600;color:#0a4e81">HomEvolve</p>
      <h1 style="margin:0 0 12px;font-size:22px">{escape(title)}</h1>
      {body_html}
    </div>
  </body>
</html>"""


def _p(text: str) -> str:
    return f'<p style="font-size:15px;line-height:22px">{text}</p>'


def _small(text: str) -> str:
    return f'<p style="font-size:13px;line-height:18px;color:#5b6e7c">{escape(text)}</p>'


def _code(code: str) -> str:
    return (
        '<p style="margin:16px 0;font-size:32px;font-weight:600;letter-spacing:6px;color:#0a4e81">'
        f"{escape(code)}</p>"
    )


_VERIFY = {
    "bg": {
        "subject": "Потвърди имейла си в HomEvolve",
        "title": "Потвърди имейла си",
        "hello": "Здравей, {name}!",
        "text": "Отвори тази връзка, за да активираш профила си:",
        "html": "Натисни бутона, за да активираш профила си.",
        "button": "Потвърди имейла",
        "note": "Връзката важи 24 часа. Ако не си създавал профил, не прави нищо.",
    },
    "en": {
        "subject": "Confirm your email for HomEvolve",
        "title": "Confirm your email",
        "hello": "Hi, {name}!",
        "text": "Open this link to activate your profile:",
        "html": "Press the button to activate your profile.",
        "button": "Confirm email",
        "note": "The link is valid for 24 hours. If you didn't create a profile, do nothing.",
    },
}


def verify_email_mail(to: str, full_name: str, link: str, lang: str | None = "bg") -> OutgoingMail:
    lang = _pick(lang)
    s = _VERIFY[lang]
    hello = s["hello"].format(name=full_name)
    hello_html = s["hello"].format(name=escape(full_name))
    button = (
        f'<p style="margin:24px 0"><a href="{escape(link)}" style="display:inline-block;background:#0a4e81;'
        'color:#ffffff;text-decoration:none;font-weight:600;padding:14px 24px;border-radius:28px">'
        f"{s['button']}</a></p>"
    )
    return OutgoingMail(
        to=to,
        subject=s["subject"],
        text=f"{hello}\n\n{s['text']}\n{link}\n\n{s['note']}",
        html=_layout(lang, s["title"], _p(f"{hello_html} {s['html']}") + button + _small(s["note"])),
    )


_CODES = {
    "reset": {
        "bg": (
            "Код за нова парола в HomEvolve",
            "Код за нова парола",
            "Кодът ти за нова парола е:",
            "Важи 15 минути. Ако не си го поискал, не прави нищо; паролата ти остава същата.",
        ),
        "en": (
            "Your HomEvolve password code",
            "Code for a new password",
            "Your code for a new password is:",
            "It is valid for 15 minutes. If you didn't ask for it, do nothing; your password stays the same.",
        ),
    },
    "profile": {
        "bg": (
            "Код за промяна в HomEvolve",
            "Код за промяна на профила",
            "Кодът ти за промяна на профила е:",
            "Важи 10 минути. Ако не си го поискал, не прави нищо.",
        ),
        "en": (
            "Your HomEvolve change code",
            "Code for a profile change",
            "Your code for the profile change is:",
            "It is valid for 10 minutes. If you didn't ask for it, do nothing.",
        ),
    },
}

_ENTER_CODE = {"bg": "Въведи този код в приложението:", "en": "Enter this code in the app:"}


def _code_mail(kind: str, to: str, code: str, lang: str | None) -> OutgoingMail:
    lang = _pick(lang)
    subject, title, intro, note = _CODES[kind][lang]
    return OutgoingMail(
        to=to,
        subject=subject,
        text=f"{intro} {code}\n\n{note}",
        html=_layout(lang, title, _p(_ENTER_CODE[lang]) + _code(code) + _small(note)),
    )


def reset_password_mail(to: str, code: str, lang: str | None = "bg") -> OutgoingMail:
    return _code_mail("reset", to, code, lang)


def profile_code_mail(to: str, code: str, lang: str | None = "bg") -> OutgoingMail:
    return _code_mail("profile", to, code, lang)


_NOTICES = {
    "email": {
        "bg": (
            "Имейлът ти в HomEvolve е променен",
            "Имейлът е променен",
            "Имейлът за вход в профила ти беше променен.",
        ),
        "en": (
            "Your HomEvolve email was changed",
            "Email changed",
            "The email you sign in with was changed.",
        ),
    },
    "password": {
        "bg": ("Паролата ти в HomEvolve е променена", "Паролата е променена", "Паролата ти беше променена."),
        "en": ("Your HomEvolve password was changed", "Password changed", "Your password was changed."),
    },
}

_NOT_YOU = {
    "bg": "Ако не си ти, свържи се с поддръжката.",
    "en": "If this wasn't you, contact support.",
}


def _security_notice(kind: str, to: str, lang: str | None) -> OutgoingMail:
    """A short "this changed on your account" message, sent after the change is saved."""
    lang = _pick(lang)
    subject, title, text = _NOTICES[kind][lang]
    return OutgoingMail(
        to=to,
        subject=subject,
        text=f"{text} {_NOT_YOU[lang]}",
        html=_layout(lang, title, _p(escape(f"{text} {_NOT_YOU[lang]}"))),
    )


def email_changed_mail(old_email: str, lang: str | None = "bg") -> OutgoingMail:
    return _security_notice("email", old_email, lang)


def password_changed_mail(to: str, lang: str | None = "bg") -> OutgoingMail:
    return _security_notice("password", to, lang)


_NOTIFICATION = {
    "bg": {
        "button": "Отвори в HomEvolve",
        "why": "Получаваш този имейл, защото си в {building} в HomEvolve.",
        "off": "Имейлите за важни известия се изключват от Профил → Известия.",
        "always": "Напомнянията за неплатени такси идват винаги.",
    },
    "en": {
        "button": "Open in HomEvolve",
        "why": "You get this email because you belong to {building} in HomEvolve.",
        "off": "Turn off emails about important notifications in Profile → Notifications.",
        "always": "Reminders about unpaid fees always arrive.",
    },
}


def notification_mail(
    to: str,
    *,
    title: str,
    detail: str,
    building: str,
    link: str,
    always: bool = False,
    lang: str | None = "bg",
) -> OutgoingMail:
    """An important notification from the bell, also sent by e-mail (notifications/email.py).

    `title` and `detail` are the same words as the push message (push/texts.py), so the bell, the
    phone and the inbox say the same thing. `always`: the kind cannot be switched off.
    """
    lang = _pick(lang)
    s = _NOTIFICATION[lang]
    footer = s["why"].format(building=building) + " " + (s["always"] if always else s["off"])
    button = (
        f'<p style="margin:24px 0"><a href="{escape(link)}" style="display:inline-block;background:#0a4e81;'
        'color:#ffffff;text-decoration:none;font-weight:600;padding:14px 24px;border-radius:28px">'
        f"{s['button']}</a></p>"
    )
    body = (
        f"{title}\n\n{detail}\n\n{s['button']}: {link}\n\n{footer}"
        if detail
        else (f"{title}\n\n{s['button']}: {link}\n\n{footer}")
    )
    return OutgoingMail(
        to=to,
        subject=f"{title} · {building}",
        text=body,
        html=_layout(lang, title, (_p(escape(detail)) if detail else "") + button + _small(footer)),
    )
