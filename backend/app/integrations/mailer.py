"""Envío de correo transaccional con la API HTTP de Brevo.

Render gratis bloquea SMTP, por eso se usa la API HTTP. La llave `BREVO_API_KEY`
nunca se versiona: se pega a mano en el panel de Render.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

import requests

from app.core.config import get_settings

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TIMEOUT_SECONDS = 10


class MailError(RuntimeError):
    """Fallo al entregar un correo a Brevo."""


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    html: str


def send_mail(mail: Mail) -> None:
    """Envía el correo con Brevo. Lanza `MailError` si no se pudo entregar."""
    settings = get_settings()
    if not settings.brevo_api_key:
        raise MailError("BREVO_API_KEY no está configurada")
    try:
        response = requests.post(
            BREVO_URL,
            headers={
                "api-key": settings.brevo_api_key,
                "content-type": "application/json",
                "accept": "application/json",
            },
            json={
                "sender": {"name": settings.mail_from_name, "email": settings.mail_from},
                "to": [{"email": mail.to}],
                "subject": mail.subject,
                "textContent": mail.text,
                "htmlContent": mail.html,
            },
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MailError(f"No se pudo contactar a Brevo: {exc}") from exc
    if not response.ok:
        raise MailError(f"Brevo respondió {response.status_code}: {response.text[:200]}")


def reset_code_mail(*, to: str, name: str, code: str, minutes: int) -> Mail:
    """Correo con el código de recuperación (se muestra como XXXX-XXXX)."""
    shown = f"{code[:4]}-{code[4:]}"
    first = escape(name.split()[0]) if name.split() else ""
    return Mail(
        to=to,
        subject="Tu código para recuperar tu contraseña de Lumi",
        text=(
            f"Hola {first},\n\nTu código de recuperación es: {shown}\n\n"
            f"Escríbelo en la app junto con tu nueva contraseña. Caduca en {minutes} "
            "minutos y solo sirve una vez.\n\n"
            "Si no lo pediste, ignora este correo: tu contraseña no cambia."
        ),
        html=(
            '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#222">'
            '<h2 style="margin-bottom:4px">Recupera tu contraseña</h2>'
            f"<p>Hola {first},</p><p>Tu código de recuperación es:</p>"
            '<p style="font-size:32px;font-weight:bold;letter-spacing:4px;background:#FFF4CC;'
            f'padding:12px 16px;border-radius:8px;text-align:center">{shown}</p>'
            f"<p>Escríbelo en la app junto con tu nueva contraseña. Caduca en {minutes} "
            "minutos y solo sirve una vez.</p>"
            '<p style="color:#666;font-size:13px">Si no lo pediste, ignora este correo: '
            "tu contraseña no cambia.</p></div>"
        ),
    )
