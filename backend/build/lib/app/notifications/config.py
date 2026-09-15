from __future__ import annotations

from dataclasses import dataclass

from app.settings import Settings


@dataclass(frozen=True)
class EmailConfig:
    enabled: bool
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_sender: str
    smtp_use_tls: bool
    smtp_use_ssl: bool
    smtp_timeout_seconds: int
    frontend_base_url: str
    max_attempts: int

    @property
    def status(self) -> str:
        if not self.enabled:
            return "disabled"
        if not self.smtp_host or not self.smtp_sender or (self.smtp_username and not self.smtp_password):
            return "incomplete"
        if self.smtp_use_tls and self.smtp_use_ssl:
            return "invalid"
        return "ready"


def read_email_config(settings: Settings) -> EmailConfig:
    """Read the complete SMTP configuration from deployment settings."""
    return EmailConfig(
        enabled=settings.email_enabled,
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_username=settings.smtp_username,
        smtp_password=settings.smtp_password.get_secret_value(),
        smtp_sender=settings.smtp_sender,
        smtp_use_tls=settings.smtp_use_tls,
        smtp_use_ssl=settings.smtp_use_ssl,
        smtp_timeout_seconds=settings.smtp_timeout_seconds,
        frontend_base_url=settings.email_frontend_base_url,
        max_attempts=settings.email_max_attempts,
    )


def validate_email_address(value: str) -> str:
    normalized = value.strip()
    if len(normalized) > 320 or normalized.count("@") != 1:
        raise ValueError("email address is invalid")
    local, domain = normalized.rsplit("@", 1)
    if not local or not domain or domain.startswith(".") or domain.endswith(".") or "." not in domain:
        raise ValueError("email address is invalid")
    if any(character.isspace() or character in "<>(),;:\\[\\]" for character in normalized):
        raise ValueError("email address is invalid")
    return normalized
