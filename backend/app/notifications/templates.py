from __future__ import annotations

# Chinese notification copy uses full-width punctuation.
# ruff: noqa: RUF001
from functools import lru_cache
from html import escape
from importlib.resources import files
from string import Template


@lru_cache(maxsize=1)
def _notification_template() -> Template:
    return Template(files("app.notifications").joinpath("task_notification.html").read_text(encoding="utf-8"))


def render_task_message(*, project: str, task_id: str, status: str, link: str) -> tuple[str, str, str]:
    # Keep user-provided project names on one line in mail headers and previews.
    project = " ".join(project.split()) or task_id
    title, description, action, color, background = {
        "completed": (
            "任务已完成", "计算已完成，请查看设计结果与质量检查。", "查看结果", "#176344", "#edf7f1",
        ),
        "failed": (
            "任务执行失败", "任务未能完成，请打开任务查看失败阶段与诊断信息。", "查看任务", "#9f3030", "#fdf0ef",
        ),
        "cancelled": (
            "任务已取消", "计算已停止，可打开任务查看状态与配置。", "查看任务", "#525f69", "#f1f3f5",
        ),
        "interrupted": (
            "任务已中断", "计算意外中断，请打开任务查看详细状态。", "查看任务", "#855210", "#fff6e8",
        ),
    }.get(status, ("任务状态更新", "请打开任务查看最新状态。", "查看任务", "#525f69", "#f1f3f5"))
    subject = f"CATIG | {title} · {project}"
    body = (
        f"{title}\n{description}\n\n"
        f"项目名称: {project}\n任务 ID: {task_id}\n\n"
        f"{action}: {link}\n\n"
        "此链接包含任务访问凭据，仅供收件人使用，请勿公开分享。\n"
        "CATIG · 系统自动发送的任务通知。\n"
    )
    html_body = _notification_template().substitute({
        key: escape(value, quote=True)
        for key, value in {
            "title": title, "description": description, "action": action,
            "project": project, "task_id": task_id, "link": link,
            "status_color": color, "status_background": background,
        }.items()
    })
    return subject, body, html_body
