from __future__ import annotations

import importlib.util
import io
import sqlite3
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "ops"
spec = importlib.util.spec_from_file_location("restore_runtime", SCRIPTS / "restore_runtime.py")
assert spec and spec.loader
restore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore)


def make_runtime(root: Path) -> None:
    root.mkdir()
    with sqlite3.connect(root / "app.db") as connection:
        connection.execute("CREATE TABLE example (id INTEGER)")
        connection.execute("INSERT INTO example VALUES (1)")
    output = root / "tasks" / "task-test" / "results.tsv"
    output.parent.mkdir(parents=True)
    output.write_text("guide\tscore\nACGT\t1\n")


def test_backup_restore_includes_task_files_and_preserves_previous_runtime(tmp_path: Path) -> None:
    runtime = tmp_path / "source"
    make_runtime(runtime)
    pending = runtime / "task-deletions" / "tsk_pending0123456789"
    pending.parent.mkdir()
    pending.touch()
    archive = tmp_path / "backup.tar.gz"
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "backup_runtime.py"),
            "--runtime-dir",
            str(runtime),
            "--reference-data-dir",
            str(tmp_path / "references"),
            "--output",
            str(archive),
        ],
        check=True,
    )
    target = tmp_path / "restored"
    make_runtime(target)
    (target / "old-marker").write_text("preserve")
    previous = restore.restore_runtime(archive, target, replace=True)
    assert previous is not None and (previous / "old-marker").read_text() == "preserve"
    assert (target / "tasks/task-test/results.tsv").read_text() == "guide\tscore\nACGT\t1\n"
    assert (target / "task-deletions" / pending.name).is_file()
    with sqlite3.connect(target / "app.db") as connection:
        assert connection.execute("SELECT id FROM example").fetchone() == (1,)


@pytest.mark.parametrize("kind", ["missing", "corrupt", "traversal", "symlink", "special", "incomplete"])
def test_invalid_backup_never_changes_existing_runtime(tmp_path: Path, kind: str) -> None:
    target = tmp_path / "runtime"
    make_runtime(target)
    original = (target / "app.db").read_bytes()
    archive = tmp_path / "invalid.tar.gz"
    if kind == "corrupt":
        archive.write_bytes(b"not an archive")
    elif kind != "missing":
        with tarfile.open(archive, "w:gz") as stream:
            member = tarfile.TarInfo("../escaped" if kind == "traversal" else "file")
            if kind == "symlink":
                member.type, member.linkname = tarfile.SYMTYPE, "/tmp"
            elif kind == "special":
                member.type = tarfile.FIFOTYPE
            stream.addfile(member, io.BytesIO())
    with pytest.raises((SystemExit, OSError, tarfile.TarError)):
        restore.restore_runtime(archive, target, replace=True)
    assert (target / "app.db").read_bytes() == original
    assert (target / "tasks/task-test/results.tsv").is_file()
    assert not (tmp_path / "escaped").exists()
    assert not list(tmp_path.glob("runtime.previous-*"))


def test_restore_rejects_broad_targets(tmp_path: Path) -> None:
    for target in (Path.home(), Path("/"), Path.cwd(), SCRIPTS.parents[1]):
        with pytest.raises(SystemExit, match="dedicated runtime"):
            restore.restore_runtime(tmp_path / "unused.tar.gz", target, replace=True)
