"""Verify deployment command composition without touching Docker services."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

MAKEFILE = Path(__file__).resolve().parents[2] / "Makefile"


@pytest.mark.parametrize("secure", [None, "true", "false"])
def test_production_cookie_policy_is_configurable(secure):
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI is required for configuration rendering")
    env = {key: value for key, value in os.environ.items() if not key.startswith("VIVO_SGRNA_")}
    if secure is not None:
        env["VIVO_SGRNA_ADMIN_COOKIE_SECURE"] = secure
    result = subprocess.run(
        ["docker", "compose", "--env-file", os.devnull,
         "-f", str(MAKEFILE.parent / "deploy" / "compose.yml"),
         "config", "--no-env-resolution", "--format", "json"],
        env=env, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    config = json.loads(result.stdout)
    assert config["services"]["api"]["environment"]["VIVO_SGRNA_ADMIN_COOKIE_SECURE"] == (secure or "true")


@pytest.fixture
def deployment_make(tmp_path):
    shutil.copyfile(MAKEFILE, tmp_path / "Makefile")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy2(MAKEFILE.parent / "scripts" / "build.sh", scripts / "build.sh")
    # Mirror the downloaded build inputs without depending on ignored local data.
    from app.design.native.build import SOURCES
    tool = tmp_path / "raw-data/crispritz/2.6.6/tool"
    for name in ["LICENSE", *("sourceCode/CRISPRofiler/" + name for name in SOURCES)]:
        source = tool / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("fixture", encoding="utf-8")
    (tmp_path / ".env").write_text("", encoding="utf-8")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "docker.log"
    stub = bindir / "docker"
    stub.write_text(
        '#!/bin/sh\n'
        'printf "%s\\n" "$*" >> "$TEST_DOCKER_LOG"\n'
        'case "$*" in *" pull"*) [ "${TEST_FAIL_PULL:-0}" != 1 ] || exit 42;; esac\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)

    def run(*args, fail_pull=False):
        env = {
            **{key: value for key, value in os.environ.items() if not key.startswith("VIVO_SGRNA_")},
            "PATH": f"{bindir}:{os.environ['PATH']}",
            "TEST_DOCKER_LOG": str(log),
            "TEST_FAIL_PULL": "1" if fail_pull else "0",
            "MAKEFLAGS": "",
            "MFLAGS": "",
        }
        result = subprocess.run(["make", "--no-print-directory", *args], cwd=tmp_path,
                                env=env, capture_output=True, text=True, timeout=10)
        calls = log.read_text().splitlines() if log.exists() else []
        return result, calls

    return run, tmp_path


def test_default_only_shows_help(deployment_make):
    run, _ = deployment_make
    result, calls = run()
    assert result.returncode == 0
    assert "make deploy" in result.stdout
    assert calls == []


def test_deploy_is_sequential_even_with_parallel_make(deployment_make):
    run, root = deployment_make
    result, calls = run("-j8", "deploy", "SERVICES=api worker")
    assert result.returncode == 0, result.stderr
    prefix = f"compose --env-file {root}/.env -f {root}/deploy/compose.yml "
    assert calls == [prefix + command for command in (
        "config --quiet", "config --images", "pull api worker",
        "up -d --no-build api worker", "ps api worker",
    )]


def test_failed_pull_does_not_start_services(deployment_make):
    run, _ = deployment_make
    result, calls = run("deploy", fail_pull=True)
    assert result.returncode != 0
    assert len(calls) == 3
    assert not any(" up " in call for call in calls)


def test_missing_env_stops_before_docker(deployment_make):
    run, root = deployment_make
    (root / ".env").unlink()
    result, calls = run("up")
    assert result.returncode != 0
    assert "Missing .env" in result.stderr
    assert calls == []


def test_invalid_service_is_rejected(deployment_make):
    run, _ = deployment_make
    result, calls = run("up", "SERVICES=unknown")
    assert result.returncode != 0
    assert calls == []


@pytest.mark.parametrize(("args", "suffix"), [
    (("admin", "ADMIN_USER=moryu"), "exec api vivo-sgrna-admin create moryu"),
    (("logs", "SERVICES=worker"), "logs --follow --tail 100 worker"),
    (("stop", "SERVICES=api worker"), "stop api worker"),
    (("down",), "down"),
])
def test_management_commands(deployment_make, args, suffix):
    run, _ = deployment_make
    result, calls = run(*args)
    assert result.returncode == 0, result.stderr
    assert len(calls) == 1 and calls[0].endswith(" " + suffix)


def test_build_without_deployment_env(deployment_make):
    run, root = deployment_make
    (root / ".env").unlink()
    result, calls = run("build")
    assert result.returncode == 0, result.stderr
    assert len(calls) == 2
    assert all(call.startswith("build --platform linux/amd64 ") for call in calls)
    assert '--build-arg CRISPRITZ_SOURCE_DIR=raw-data/crispritz/2.6.6/tool' in calls[0]
    assert '--build-arg' not in calls[1]
    assert not any(call.startswith("push ") for call in calls)


def test_push_forwards_build_arguments(deployment_make):
    run, _ = deployment_make
    result, calls = run("push", "BUILD_ARGS=--registry '' --tag release-test --platform linux/arm64 --no-cache")
    assert result.returncode == 0, result.stderr
    assert len(calls) == 4
    assert all(call.startswith("build --platform linux/arm64 --no-cache ") for call in calls[:2])
    assert "-t leeoluo/vivo-sgrna-backend:release-test" in calls[0]
    assert calls[2:] == [
        "push leeoluo/vivo-sgrna-backend:release-test",
        "push leeoluo/vivo-sgrna-frontend:release-test",
    ]


def test_make_build_rejects_invalid_platform_before_docker(deployment_make):
    run, _ = deployment_make
    result, calls = run("build", "BUILD_ARGS=--platform invalid")
    assert result.returncode != 0
    assert calls == []


@pytest.mark.parametrize("target", ["build", "push"])
def test_missing_build_sources_explain_preparation_before_docker(deployment_make, target):
    run, root = deployment_make
    (root / "raw-data/crispritz/2.6.6/tool/sourceCode/CRISPRofiler/include/crispritz.h").unlink()
    result, calls = run(target)
    assert result.returncode != 0
    assert "python3 scripts/download_reference_data.py --group tools" in result.stderr
    assert calls == []


@pytest.mark.parametrize("target", ["build", "push"])
@pytest.mark.parametrize("partial_raw", [False, True])
def test_build_reuses_complete_reference_sources(deployment_make, target, partial_raw):
    run, root = deployment_make
    raw = root / "raw-data/crispritz/2.6.6/tool"
    reference = root / "reference-data/offtarget/crispritz/2.6.6/tool"
    reference.parent.mkdir(parents=True)
    shutil.move(str(raw), reference)
    if partial_raw:
        raw.mkdir()
        (raw / 'LICENSE').write_text('incomplete raw input')
    result, calls = run(target)
    assert result.returncode == 0, result.stderr
    assert '--build-arg CRISPRITZ_SOURCE_DIR=reference-data/offtarget/crispritz/2.6.6/tool' in calls[0]
    assert '--build-arg' not in calls[1]
    assert len(calls) == (4 if target == 'push' else 2)
    assert (reference / 'LICENSE').read_text() == 'fixture'


def test_build_prefers_complete_raw_sources(deployment_make):
    run, root = deployment_make
    raw = root / "raw-data/crispritz/2.6.6/tool"
    reference = root / "reference-data/offtarget/crispritz/2.6.6/tool"
    shutil.copytree(raw, reference)
    result, calls = run('build')
    assert result.returncode == 0, result.stderr
    assert '--build-arg CRISPRITZ_SOURCE_DIR=raw-data/crispritz/2.6.6/tool' in calls[0]
