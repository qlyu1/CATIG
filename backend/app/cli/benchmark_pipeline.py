from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from app.design.profile import PROFILE_ID


def _directory_size(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _max_rss() -> int:
    value = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    # macOS reports bytes; Linux reports KiB.
    return int(value if sys.platform == "darwin" else value * 1024)


def run_benchmark(
    *,
    input_path: Path,
    reference_root: Path,
    reference_release: str,
    output_root: Path,
    task_id_prefix: str,
    runs: int,
    threads: int,
    timeout_seconds: int,
) -> dict[str, object]:
    if runs < 1 or runs > 10:
        raise ValueError("runs must be between 1 and 10")
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=False)
    measurements: list[dict[str, object]] = []
    for index in range(1, runs + 1):
        output_directory = output_root / f"run-{index:02d}"
        command = [
            sys.executable,
            "-m",
            "app.worker.pipeline_runner",
            "--input",
            str(input_path.resolve()),
            "--output",
            str(output_directory),
            "--reference-root",
            str(reference_root.resolve()),
            "--task-id",
            f"{task_id_prefix}-{index:02d}",
            "--reference-release",
            reference_release,
            "--threads",
            str(threads),
            "--timeout-seconds",
            str(timeout_seconds),
        ]
        started = time.perf_counter()
        completed = subprocess.run(
            command,
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds + 60,
            env=os.environ.copy(),
        )
        elapsed = round(time.perf_counter() - started, 6)
        log_path = output_root / f"run-{index:02d}.log"
        log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8")
        measurements.append(
            {
                "run": index,
                "returncode": completed.returncode,
                "wall_seconds": elapsed,
                "output_bytes": _directory_size(output_directory) if output_directory.exists() else 0,
                "log": log_path.name,
            }
        )
    return {
        "schema_version": "1.0",
        "pipeline": PROFILE_ID,
        "reference_release": reference_release,
        "runs": measurements,
        "child_max_rss_bytes": _max_rss(),
        "all_succeeded": all(item["returncode"] == 0 for item in measurements),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Benchmark the real v2 design pipeline on a supplied specification")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--reference-release", required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--task-id-prefix", default="tsk_benchmark")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--timeout-seconds", type=int, default=86_400)
    parser.add_argument("--json-output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = run_benchmark(
        input_path=args.input,
        reference_root=args.reference_root,
        reference_release=args.reference_release,
        output_root=args.output_root,
        task_id_prefix=args.task_id_prefix,
        runs=args.runs,
        threads=args.threads,
        timeout_seconds=args.timeout_seconds,
    )
    serialized = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(serialized, encoding="utf-8")
    print(serialized, end="")
    return 0 if report["all_succeeded"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
