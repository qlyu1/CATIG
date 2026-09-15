from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.settings import PROJECT_ROOT, Settings


def test_task_timeout_defaults_to_24_hours_and_remains_configurable(monkeypatch) -> None:
    monkeypatch.delenv("VIVO_SGRNA_WORKER_TASK_TIMEOUT_SECONDS", raising=False)
    assert Settings().worker_task_timeout_seconds == 86_400
    monkeypatch.setenv("VIVO_SGRNA_WORKER_TASK_TIMEOUT_SECONDS", "14400")
    assert Settings().worker_task_timeout_seconds == 14_400


def test_project_env_is_independent_of_working_directory(tmp_path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("VIVO_SGRNA_SMTP_HOST=mail.test\nVIVO_SGRNA_API_PORT=8100\n")
    monkeypatch.setitem(Settings.model_config, "env_file", env_file)
    other = tmp_path / "backend"
    other.mkdir()
    monkeypatch.chdir(other)
    assert Settings().smtp_host == "mail.test"
    assert Settings().api_port == 8100
    monkeypatch.setenv("VIVO_SGRNA_API_PORT", "8200")
    assert Settings().api_port == 8200


def test_bare_alembic_uses_application_database_from_environment(tmp_path: Path) -> None:
    database = tmp_path / "runtime" / "fresh%database.db"
    env = {**os.environ, "VIVO_SGRNA_DATABASE_URL": f"sqlite+aiosqlite:///{database}"}
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(PROJECT_ROOT / "backend/alembic.ini"), "upgrade", "head"],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
    )
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("20260914_0003",)
        assert connection.execute("SELECT count(*) FROM design_tasks").fetchone() == (0,)
