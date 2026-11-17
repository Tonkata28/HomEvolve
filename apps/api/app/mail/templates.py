"""E-mail texts. Bulgarian only; values typed by people are escaped before they reach HTML."""

from html import escape

from app.mail.service import OutgoingMail


def _layout(title: str, body_html: str) -> str:
    return f"""<!doctype html>
<html lang="bg">
  <body style="margin:0;padding:24px;background:#f0f5fa;font-family:'Sofia Sans',sans-serif;color:#182b36">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:22px;padding:24px">
      <p style="margin:0 0 16px;font-size:20px;font-weight:600;color:#0a4e81">HomEvolve</p>
      <h1 style="margin:0 0 12px;font-size:22px">{escape(title)}</h1>
      {body_html}
    </div>
  </body>
</html>"""


def verify_email_mail(to: str, full_name: str, link: str) -> OutgoingMail:
    return OutgoingMail(
        to=to,
        subject="Потвърди имейла си в HomEvolve",
        text=(
            f"Здравей, {full_name}!\n\nОтвори тази връзка, за да активираш профила си:\n{link}\n\n"
            "Връзката важи 24 часа. Ако не си създавал профил, не прави нищо."
        ),
        html=_layout(
            "Потвърди имейла си",
            f"""<p style="font-size:15px;line-height:22px">Здравей, {escape(full_name)}! Натисни бутона, за да активираш профила си.</p>
       <p style="margin:24px 0"><a href="{escape(link)}" style="display:inline-block;background:#0a4e81;color:#ffffff;text-decoration:none;font-weight:600;padding:14px 24px;border-radius:28px">Потвърди имейла</a></p>
       <p style="font-size:13px;line-height:18px;color:#5b6e7c">Връзката важи 24 часа. Ако не си създавал профил, не прави нищо.</p>""",
        ),
    )


def reset_password_mail(to: str, code: str) -> OutgoingMail:
    return OutgoingMail(
        to=to,
        subject="Код за нова парола в HomEvolve",
        text=(
            f"Кодът ти за нова парола е: {code}\n\n"
            "Важи 15 минути. Ако не си го поискал, не прави нищо; паролата ти остава същата."
        ),
        html=_layout(
            "Код за нова парола",
            f"""<p style="font-size:15px;line-height:22px">Въведи този код в приложението:</p>
       <p style="margin:16px 0;font-size:32px;font-weight:600;letter-spacing:6px;color:#0a4e81">{escape(code)}</p>
       <p style="font-size:13px;line-height:18px;color:#5b6e7c">Важи 15 минути. Ако не си го поискал, не прави нищо; паролата ти остава същата.</p>""",
        ),
    )


def profile_code_mail(to: str, code: str) -> OutgoingMail:
    return OutgoingMail(
        to=to,
        subject="Код за промяна в HomEvolve",
        text=f"Кодът ти за промяна на профила е: {code}\n\nВажи 10 минути. Ако не си го поискал, не прави нищо.",
        html=_layout(
            "Код за промяна на профила",
            f"""<p style="font-size:15px;line-height:22px">Въведи този код в приложението:</p>
       <p style="margin:16px 0;font-size:32px;font-weight:600;letter-spacing:6px;color:#0a4e81">{escape(code)}</p>
       <p style="font-size:13px;line-height:18px;color:#5b6e7c">Важи 10 минути. Ако не си го поискал, не прави нищо.</p>""",
        ),
    )


def _security_notice(to: str, subject: str, title: str, text: str) -> OutgoingMail:
    """A short "this changed on your account" message, sent after the change is saved."""
    return OutgoingMail(
        to=to,
        subject=subject,
        text=f"{text} Ако не си ти, свържи се с поддръжката.",
        html=_layout(
            title,
            f"""<p style="font-size:15px;line-height:22px">{escape(text)} Ако не си ти, свържи се с поддръжката.</p>""",
        ),
    )


def email_changed_mail(old_email: str) -> OutgoingMail:
    return _security_notice(
        old_email,
        "Имейлът ти в HomEvolve е променен",
        "Имейлът е променен",
        "Имейлът за вход в профила ти беше променен.",
    )


def password_changed_mail(to: str) -> OutgoingMail:
    return _security_notice(
        to, "Паролата ти в HomEvolve е променена", "Паролата е променена", "Паролата ти беше променена."
    )
