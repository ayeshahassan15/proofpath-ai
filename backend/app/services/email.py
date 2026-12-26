"""Transactional email. Uses SMTP when configured; otherwise logs (development only)."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.core.config import get_settings
from app.core.logging import get_logger, log_event

logger = get_logger(__name__)


def send_email(to: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if not settings.email_configured:
        if not settings.is_production:
            # Development convenience: links appear in the server log. Never in production.
            log_event(logger, "email.not_configured.dev_output", subject=subject, body_preview=body)
        else:
            log_event(logger, "email.not_configured", subject=subject)
        return False
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    # RFC 5322 requires Date and recommends Message-ID; mail servers expect both.
    msg["Date"] = formatdate()
    msg["Message-ID"] = make_msgid(domain=parseaddr(settings.smtp_from)[1].rpartition("@")[2] or "localhost")
    msg.set_content(body)
    try:
        tls = ssl.create_default_context()  # verify the server before sending the login
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, 465, timeout=15, context=tls)  # type: ignore[arg-type]
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)  # type: ignore[arg-type]
        with server as smtp:
            if settings.smtp_port != 465:
                smtp.starttls(context=tls)
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception:  # pragma: no cover - network
        logger.exception("Failed to send email")
        return False
