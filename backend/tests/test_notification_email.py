from __future__ import annotations

import smtplib
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from unittest.mock import MagicMock

import pytest

from app.db import DesignTaskRecord
from app.notifications.config import read_email_config
from app.notifications.email import EmailDeliveryError, send_message
from app.notifications.service import _task_message
from app.notifications.templates import render_task_message
from app.settings import Settings


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self.tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.hrefs.extend(value for key, value in attrs if key == "href" and value is not None)


@pytest.mark.parametrize(
    ("status", "title", "action"),
    [
        ("completed", "任务已完成", "查看结果"),
        ("failed", "任务执行失败", "查看任务"),
        ("cancelled", "任务已取消", "查看任务"),
        ("interrupted", "任务已中断", "查看任务"),
        ("unknown", "任务状态更新", "查看任务"),
    ],
)
def test_task_template_has_consistent_plain_and_html_content(status: str, title: str, action: str) -> None:
    link = "https://catig.example/tasks/tsk_123#access_token=tat_test"
    subject, body, html_body = render_task_message(project="Human library", task_id="tsk_123", status=status, link=link)
    assert subject == f"CATIG | {title} · Human library"
    for value in (title, "Human library", "tsk_123", link, action, "请勿公开分享"):
        assert value in body
        assert value in html_body
    if status != "completed":
        assert "任务已完成" not in html_body
        assert "查看结果" not in html_body
    parser = Links()
    parser.feed(html_body)
    assert parser.hrefs == [link, link]
    assert not {"img", "script", "iframe", "link"} & set(parser.tags)


def test_template_escapes_user_content_and_normalizes_subject() -> None:
    project = '<script>alert("x")</script> & library\r\nBcc: attacker@example.org'
    link = 'https://catig.example/tasks/123?a=1&b="2"#access_token=tat_test'
    subject, body, html_body = render_task_message(project=project, task_id="tsk_123", status="completed", link=link)
    assert "\r" not in subject and "\n" not in subject
    assert "&lt;script&gt;" in html_body
    assert "&amp; library" in html_body
    assert link in body
    parser = Links()
    parser.feed(html_body)
    assert "script" not in parser.tags
    assert parser.hrefs == [link, link]


def test_worker_template_builds_one_correct_fragment_link() -> None:
    config = read_email_config(Settings(email_frontend_base_url="https://catig.example/"))
    task = DesignTaskRecord(public_id="tsk_123", status="completed", specification={"project": {"name": "Human"}})
    _, body, html_body = _task_message(config, task, "token+test/=")
    link = "https://catig.example/tasks/tsk_123#access_token=token%2Btest%2F%3D"
    assert link in body
    parser = Links()
    parser.feed(html_body)
    assert parser.hrefs == [link, link]


@pytest.mark.asyncio
@pytest.mark.parametrize("use_ssl", [False, True])
@pytest.mark.parametrize("include_html", [False, True])
async def test_smtp_sends_alternative_parts_without_changing_transport(
    monkeypatch: pytest.MonkeyPatch, use_ssl: bool, include_html: bool,
) -> None:
    smtp = MagicMock()
    factory = MagicMock()
    factory.return_value.__enter__.return_value = smtp
    monkeypatch.setattr(smtplib, "SMTP_SSL" if use_ssl else "SMTP", factory)
    config = read_email_config(Settings(
        email_enabled=True, smtp_host="smtp.example.org", smtp_port=465 if use_ssl else 587,
        smtp_username="notify@example.org", smtp_password="test-password", smtp_sender="notify@example.org",
        smtp_use_ssl=use_ssl, smtp_use_tls=not use_ssl,
    ))
    html_body = "<html><body>任务已完成</body></html>" if include_html else None
    await send_message(config, "recipient@example.org", "CATIG | 任务已完成", "纯文本正文", html_body=html_body)
    factory.assert_called_once_with("smtp.example.org", config.smtp_port, timeout=config.smtp_timeout_seconds)
    assert smtp.starttls.call_count == (0 if use_ssl else 1)
    smtp.login.assert_called_once_with("notify@example.org", "test-password")
    message = smtp.send_message.call_args.args[0]
    parsed = BytesParser(policy=policy.default).parsebytes(message.as_bytes())
    assert parsed["Subject"] == "CATIG | 任务已完成"
    assert parsed["To"] == "recipient@example.org"
    assert parsed.get_body(preferencelist=("plain",)).get_content() == "纯文本正文\n"
    assert parsed.get_content_type() == ("multipart/alternative" if include_html else "text/plain")
    if include_html:
        assert parsed.get_body(preferencelist=("html",)).get_content() == html_body + "\n"
        assert [part.get_content_type() for part in parsed.iter_parts()] == ["text/plain", "text/html"]
    smtp.send_message.side_effect = smtplib.SMTPException("connection failed")
    with pytest.raises(EmailDeliveryError):
        await send_message(config, "recipient@example.org", "CATIG", "正文", html_body=html_body)
