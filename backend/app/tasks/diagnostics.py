from __future__ import annotations

import os
import re
from pathlib import Path

from app.tasks.artifacts import task_workspace

MAX_DIAGNOSTIC_BYTES = 32 * 1024
_ABSOLUTE_PATH_PATTERN = re.compile(r"(?<![A-Za-z0-9_])/(?:[^\s\n\r:]+)")
_SECRET_LINE_PATTERN = re.compile(
    r"(?im)^.*(?:password|secret|token|api[_ -]?key|authorization|bearer|cookie|credential).*$(?:\n|$)"
)
PUBLIC_MESSAGES = {
    "TASK_INPUT_PREPARATION_FAILED": "The task input could not be prepared",
    "DESIGN_RUNNER_START_FAILED": "The scientific design runner could not be started",
    "DESIGN_RUNNER_TIMEOUT": "The scientific design pipeline exceeded its execution time limit",
    "DESIGN_ARTIFACT_INVALID": "The scientific design pipeline did not produce a complete artifact set",
    "DESIGN_PIPELINE_FAILED": "The scientific design pipeline did not complete successfully",
    "DESIGN_RUNNER_PROTOCOL_ERROR": "The scientific design runner returned an invalid response",
    "DESIGN_RUNNER_STREAM_UNAVAILABLE": "The scientific design runner output is unavailable",
}
PUBLIC_REASONS = {
    "exec format error": "The installed tool binary does not match the worker platform.",
    "permission denied": "The worker lacks permission to access a required resource or executable.",
    "no space left on device": "The worker has insufficient disk space.",
    "no such file or directory": "A required input file or executable is unavailable.",
    "cannot allocate memory": "The worker has insufficient memory.",
}


def diagnostic_path(runtime_dir: Path, task_id: str, diagnostic_id: str) -> Path:
    """Return the only supported on-disk location for a task diagnostic."""

    if not re.fullmatch(r"diag_[A-Za-z0-9_-]{1,80}", diagnostic_id):
        raise ValueError("diagnostic ID is not safe for a workspace path")
    task_root = task_workspace(runtime_dir, task_id)
    diagnostics_root = task_root / "diagnostics"
    path = (diagnostics_root / f"{diagnostic_id}.log").resolve()
    if diagnostics_root.is_symlink() or path.parent != diagnostics_root:
        raise ValueError("diagnostic path escaped the task workspace")
    return path


def write_failure_diagnostic(
    runtime_dir: Path,
    task_id: str,
    diagnostic_id: str,
    *,
    error_code: str,
    error_message: str,
    cause: BaseException,
    source_paths: tuple[Path, ...] = (),
) -> None:
    """Separate an allowlisted public summary from restricted operator details."""

    path = diagnostic_path(runtime_dir, task_id, diagnostic_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        f"error_code: {error_code}",
        f"message: {error_message}",
        f"exception: {type(cause).__name__}: {cause}",
    ]
    for source_path in source_paths:
        try:
            if not source_path.is_file():
                continue
            content = _read_source_tail(source_path)
        except OSError:
            continue
        if content:
            sections.append(f"[{source_path.name}]\n{content}")

    details = "\n\n".join(sections)
    private_path = path.with_suffix(".private.log")
    if private_path.is_symlink():
        raise ValueError("private diagnostic must not be a symbolic link")
    with private_path.open("w", encoding="utf-8") as stream:
        private_path.chmod(0o600)
        stream.write(sanitize_diagnostic_text(details))
    code = error_code if error_code in PUBLIC_MESSAGES else "DESIGN_PIPELINE_FAILED"
    sections = [f"error_code: {code}", f"message: {PUBLIC_MESSAGES[code]}"]
    sections.extend(f"reason: {reason}" for match, reason in PUBLIC_REASONS.items() if match in details.lower())
    sections.append("action: Contact the administrator with the task ID and diagnostic ID.")
    safe_text = "\n".join(sections)
    temporary_path = path.with_suffix(".tmp")
    if temporary_path.is_symlink():
        raise ValueError("temporary diagnostic must not be a symbolic link")
    temporary_path.write_text(safe_text, encoding="utf-8")
    temporary_path.replace(path)


def read_diagnostic(runtime_dir: Path, task_id: str, diagnostic_id: str) -> tuple[str | None, bool]:
    """Read a bounded diagnostic and report whether it was truncated."""

    path = diagnostic_path(runtime_dir, task_id, diagnostic_id)
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_DIAGNOSTIC_BYTES + 1)
    except OSError:
        return None, False
    truncated = len(raw) > MAX_DIAGNOSTIC_BYTES or b"[diagnostic truncated]" in raw
    if truncated:
        raw = raw[:MAX_DIAGNOSTIC_BYTES]
    # Revalidate on read as old deployments may have persisted raw tracebacks.
    allowed = {f"error_code: {code}" for code in PUBLIC_MESSAGES}
    allowed.update(f"message: {message}" for message in PUBLIC_MESSAGES.values())
    allowed.update(f"reason: {reason}" for reason in PUBLIC_REASONS.values())
    allowed.add("action: Contact the administrator with the task ID and diagnostic ID.")
    lines = [line for line in raw.decode("utf-8", errors="replace").splitlines() if line in allowed]
    return "\n".join(lines) or "Detailed diagnostics are available to the server administrator.", truncated


def sanitize_diagnostic_text(value: str) -> str:
    """Remove obvious secrets and host-specific absolute paths from diagnostics."""

    without_secret_lines = _SECRET_LINE_PATTERN.sub("[redacted sensitive line]\n", value)
    without_paths = _ABSOLUTE_PATH_PATTERN.sub("<server-path>", without_secret_lines)
    encoded = without_paths.encode("utf-8", errors="replace")
    if len(encoded) > MAX_DIAGNOSTIC_BYTES:
        marker = b"\n[diagnostic truncated]\n"
        content_budget = MAX_DIAGNOSTIC_BYTES - len(marker)
        head_budget = min(8 * 1024, content_budget // 2)
        tail_budget = content_budget - head_budget
        head = encoded[:head_budget].decode("utf-8", errors="ignore")
        tail = encoded[-tail_budget:].decode("utf-8", errors="ignore")
        return head + marker.decode("ascii") + tail
    return without_paths


def read_admin_diagnostic(runtime_dir: Path, task_id: str, diagnostic_id: str) -> tuple[str | None, bool]:
    """Administrator-only, bounded traceback; never an arbitrary file reader."""
    try:
        path = diagnostic_path(runtime_dir, task_id, diagnostic_id)
    except ValueError:
        return None, False
    # Older deployments stored details in .log before introducing .private.log.
    for source in (path.with_suffix(".private.log"), path):
        try:
            descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                raw = stream.read(MAX_DIAGNOSTIC_BYTES + 1)
                truncated = len(raw) > MAX_DIAGNOSTIC_BYTES
                if truncated:
                    stream.seek(-MAX_DIAGNOSTIC_BYTES, os.SEEK_END)
                    # Drop a potentially partial sensitive line at the tail boundary.
                    tail = stream.read(MAX_DIAGNOSTIC_BYTES).partition(b"\n")[2]
                    raw = raw[:MAX_DIAGNOSTIC_BYTES] + b"\n[diagnostic truncated]\n" + tail
        except FileNotFoundError:
            continue
        except OSError:
            return None, False
        text = sanitize_diagnostic_text(raw.decode("utf-8", errors="replace"))
        return text or None, truncated or "[diagnostic truncated]" in text
    return None, False


def _read_source_tail(path: Path) -> str:
    """Read only the most recent bounded portion of a worker log."""

    with path.open("rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(max(0, size - MAX_DIAGNOSTIC_BYTES))
        return handle.read(MAX_DIAGNOSTIC_BYTES).decode("utf-8", errors="replace")
