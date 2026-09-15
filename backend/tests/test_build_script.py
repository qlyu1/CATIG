"""Exercise the release command without building or publishing Docker images."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build.sh"


def run_build(*args: str, fail_frontend: bool = False) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("VIVO_SGRNA_")}
    env["TEST_FAIL_FRONTEND"] = "1" if fail_frontend else "0"
    shell = '''
docker() {
  printf 'DOCKER %s\\n' "$*"
  if [[ "$TEST_FAIL_FRONTEND" == 1 && "$1" == build && "$*" == *frontend.Dockerfile* ]]; then
    return 42
  fi
}
export -f docker
exec bash "$@"
'''
    return subprocess.run(["bash", "-c", shell, "build-test", str(SCRIPT), *args],
                          env=env, text=True, capture_output=True, timeout=10)


@pytest.mark.parametrize("platform", ["linux/amd64", "linux/arm64"])
def test_build_uses_one_platform_for_both_images(platform: str) -> None:
    result = run_build("--platform", platform, "--tag", "test", "--registry", "example.org/", "--push")
    assert result.returncode == 0, result.stderr
    commands = [line for line in result.stdout.splitlines() if line.startswith("DOCKER ")]
    assert len(commands) == 4
    assert all(f"build --platform {platform}" in command for command in commands[:2])
    assert all("example.org/leeoluo/vivo-sgrna-" in command for command in commands)
    assert all(command.startswith("DOCKER push ") for command in commands[2:])


def test_default_build_is_amd64_without_push() -> None:
    result = run_build("--registry", "", "--no-cache")
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("DOCKER build --platform linux/amd64 --no-cache") == 2
    assert "DOCKER push" not in result.stdout


@pytest.mark.parametrize("args", [("--platform",), ("--platform", "linux/amd64,linux/arm64")])
def test_invalid_platform_does_not_build(args: tuple[str, ...]) -> None:
    result = run_build(*args)
    assert result.returncode == 2
    assert "DOCKER " not in result.stdout


def test_failed_build_does_not_publish() -> None:
    result = run_build("--push", fail_frontend=True)
    assert result.returncode == 42
    assert "DOCKER push" not in result.stdout
