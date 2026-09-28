from __future__ import annotations

from pathlib import Path

import pytest

from app.tasks.diagnostics import (
    MAX_DIAGNOSTIC_BYTES,
    diagnostic_path,
    read_admin_diagnostic,
    read_diagnostic,
    write_failure_diagnostic,
)


def test_failure_diagnostic_is_bounded_and_redacts_host_details(tmp_path: Path) -> None:
    task_id = "tsk_0123456789abcdef"
    diagnostic_id = "diag_0123456789"
    source = tmp_path / "runner.log"
    source.write_text(
        "CRISPRitz failed at /srv/vivo-sgrna/runtime\n" + ("detail\n" * 20_000),
        encoding="utf-8",
    )

    write_failure_diagnostic(
        tmp_path,
        task_id,
        diagnostic_id,
        error_code="DESIGN_PIPELINE_FAILED",
        error_message="The scientific design pipeline did not complete successfully",
        cause=RuntimeError("runner failed at /home/worker/project"),
        source_paths=(source,),
    )

    log, truncated = read_diagnostic(tmp_path, task_id, diagnostic_id)

    assert log is not None
    assert truncated is False
    assert len(log.encode("utf-8")) <= MAX_DIAGNOSTIC_BYTES
    assert "/srv/vivo-sgrna" not in log
    assert "/home/worker" not in log
    assert "DESIGN_PIPELINE_FAILED" in log
    private = diagnostic_path(tmp_path, task_id, diagnostic_id).with_suffix(".private.log")
    assert private.stat().st_size <= MAX_DIAGNOSTIC_BYTES
    assert private.stat().st_mode & 0o777 == 0o600


def test_public_diagnostic_never_exposes_tracebacks_or_credentials(tmp_path: Path) -> None:
    task_id, diagnostic_id = "tsk_0123456789abcdef", "diag_0123456789"
    source = tmp_path / "runner.log"
    source.write_text(
        "Traceback (most recent call last):\n  run_internal_sql()\n"
        "Authorization: Bearer synthetic-credential\npassword=private\nExec format error\n"
    )
    write_failure_diagnostic(
        tmp_path,
        task_id,
        diagnostic_id,
        error_code="DESIGN_PIPELINE_FAILED",
        error_message="sensitive message",
        cause=RuntimeError("sensitive exception"),
        source_paths=(source,),
    )
    log, _ = read_diagnostic(tmp_path, task_id, diagnostic_id)
    assert log and "binary does not match" in log
    assert not any(value in log for value in ("Traceback", "run_internal_sql", "synthetic", "sensitive", "password"))
    # Old log files also pass through the public allowlist on read.
    diagnostic_path(tmp_path, task_id, diagnostic_id).write_text(source.read_text())
    legacy, _ = read_diagnostic(tmp_path, task_id, diagnostic_id)
    assert legacy and "synthetic" not in legacy and "Traceback" not in legacy


def test_diagnostic_directory_cannot_link_outside_task(tmp_path: Path) -> None:
    path = diagnostic_path(tmp_path, "tsk_0123456789abcdef", "diag_0123456789")
    path.parent.parent.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    path.parent.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="escaped"):
        diagnostic_path(tmp_path, "tsk_0123456789abcdef", "diag_0123456789")


def test_missing_diagnostic_is_reported_without_error(tmp_path: Path) -> None:
    log, truncated = read_diagnostic(tmp_path, "tsk_0123456789abcdef", "diag_0123456789")

    assert log is None
    assert truncated is False


def test_admin_reads_private_traceback_but_secrets_stay_redacted(tmp_path: Path) -> None:
    task_id, diag_id = "tsk_0123456789abcdef", "diag_admin_test"
    path = diagnostic_path(tmp_path, task_id, diag_id)
    path.parent.mkdir(parents=True)
    path.write_text("public summary")
    private = path.with_suffix(".private.log")
    private.write_text('Traceback:\nFile "/srv/private/pipeline.py", line 10\npassword=secret-value\n'
                       'RuntimeError: CRISPRitz target file exceeds the configured row limit\n')
    log, truncated = read_admin_diagnostic(tmp_path, task_id, diag_id)
    assert log and "Traceback" in log and "configured row limit" in log
    assert "secret-value" not in log and "/srv/private" not in log
    assert truncated is False
    assert "Traceback" not in (read_diagnostic(tmp_path, task_id, diag_id)[0] or "")


def test_admin_diagnostic_legacy_tail_and_unavailable_files(tmp_path: Path) -> None:
    task_id, diag_id = "tsk_0123456789abcdef", "diag_admin_test"
    assert read_admin_diagnostic(tmp_path, task_id, diag_id) == (None, False)
    path = diagnostic_path(tmp_path, task_id, diag_id)
    path.parent.mkdir(parents=True)
    path.write_text("Traceback: start\n" + "details\n" * 20000 + "RuntimeError: root cause\n")
    log, truncated = read_admin_diagnostic(tmp_path, task_id, diag_id)
    assert truncated and log and len(log.encode()) <= MAX_DIAGNOSTIC_BYTES
    assert "Traceback: start" in log and "RuntimeError: root cause" in log
    private = path.with_suffix(".private.log")
    private.symlink_to(path)
    assert read_admin_diagnostic(tmp_path, task_id, diag_id) == (None, False)
    assert read_admin_diagnostic(tmp_path, task_id, "../escape") == (None, False)


def test_admin_legacy_tail_never_exposes_a_partial_secret_line(tmp_path: Path) -> None:
    task_id, diag_id = "tsk_0123456789abcdef", "diag_admin_test"
    path = diagnostic_path(tmp_path, task_id, diag_id)
    path.parent.mkdir(parents=True)
    path.write_text("Traceback: start\npassword=" + "sensitive-value" * 5000 + "\nRuntimeError: final cause\n")
    log, truncated = read_admin_diagnostic(tmp_path, task_id, diag_id)
    assert truncated and log and "RuntimeError: final cause" in log
    assert "sensitive-value" not in log
