from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage

from app.notifications.config import EmailConfig


class EmailDeliveryError(RuntimeError):
    pass


def _send_message(config: EmailConfig, recipient: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = config.smtp_sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    smtp_class = smtplib.SMTP_SSL if config.smtp_use_ssl else smtplib.SMTP
    try:
        with smtp_class(config.smtp_host, config.smtp_port, timeout=config.smtp_timeout_seconds) as smtp:
            if config.smtp_use_tls and not config.smtp_use_ssl:
                smtp.starttls()
            if config.smtp_username:
                smtp.login(config.smtp_username, config.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        raise EmailDeliveryError("SMTP delivery failed") from error


async def send_message(config: EmailConfig, recipient: str, subject: str, body: str) -> None:
    if config.status != "ready":
        raise EmailDeliveryError("email delivery is not configured")
    await asyncio.to_thread(_send_message, config, recipient, subject, body)
