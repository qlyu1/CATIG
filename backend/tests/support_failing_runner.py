from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NoReturn


def main() -> NoReturn:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--reference-release", required=True)
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--timeout-seconds", type=int, required=True)
    args = parser.parse_args()
    json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps({"type": "progress", "stage": "candidate_generation", "progress": 0.2}), flush=True)
    print("algorithm failed at /srv/vivo-sgrna/runtime", file=sys.stderr, flush=True)
    raise SystemExit(17)


if __name__ == "__main__":
    main()
