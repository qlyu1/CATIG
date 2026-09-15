from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import NoReturn


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--reference-release", required=True)
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--timeout-seconds", type=int, required=True)
    return parser.parse_args()


def main() -> NoReturn:
    args = parse_args()
    json.loads(args.input.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=False)
    print(
        json.dumps(
            {"type": "progress", "stage": "candidate_generation", "progress": 0.25},
            separators=(",", ":"),
        ),
        flush=True,
    )
    time.sleep(30)
    raise SystemExit(0)


if __name__ == "__main__":
    main()
