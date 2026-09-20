from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import NoReturn

from app.resources import ReferenceRegistry


def emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, separators=(",", ":")), flush=True)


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
    specification = json.loads(args.input.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "specification.json").write_text(
        json.dumps(specification, indent=2) + "\n",
        encoding="utf-8",
    )
    (args.output / "result.json").write_text(
        json.dumps(
            {
                "schema_version": "1.3",
                "task_id": args.task_id,
                "scientific_status": "failed",
                "algorithm_profile_id": "contexttss-crispr-v2",
                "algorithm_profile_version": "0.2.0",
                "reference_release_id": args.reference_release,
                "summary": {
                    "target_count": 1,
                    "designed_target_count": 0,
                    "partial_target_count": 0,
                    "failed_target_count": 1,
                    "candidate_count": 0,
                    "shortlist_count": 0,
                    "selected_guide_count": 0,
                    "coverage_fraction": 0,
                    "qc_status": "fail",
                },
                "off_target": {
                    "status": "not_run",
                    "engine": "CRISPRitz",
                    "engine_version": "2.6.6",
                    "score_model": "CFD",
                    "maximum_mismatches": 3,
                    "searched_guide_count": 0,
                    "bulges_included": False,
                    "population_variants_included": False,
                },
                "limitations": [],
                "genes": [
                    {
                        "gene_id": "ENSG00000092054",
                        "gene_symbol": "MYH7",
                        "status": "failed",
                        "failure_code": "NO_ELIGIBLE_GUIDE_AFTER_OFF_TARGET",
                        "candidate_count": 0,
                        "eligible_candidate_count": 0,
                        "shortlist_count": 0,
                        "selected_guide_count": 0,
                        "target_evidence": {
                            "kind": "tss",
                            "context_id": "human:cardiomyocyte-abcd1234",
                            "context_name": "cardiomyocyte",
                            "evaluated_peak_count": 0,
                            "selected_peaks": [],
                        },
                        "guides": [],
                    }
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (args.output / "qc_report.json").write_text(
        json.dumps(
            {
                "schema_version": "1.1",
                "task_id": args.task_id,
                "overall_status": "fail",
                "checks": [
                    {
                        "category": "input",
                        "status": "pass",
                        "code": "SPECIFICATION_VALID",
                        "title": "The versioned specification passed validation",
                    }
                ],
                "limitations": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (args.output / "selected_library.csv").write_text("guide_id,sequence\n", encoding="utf-8")
    (args.output / "all_candidates.csv").write_text("guide_id,sequence\n", encoding="utf-8")
    snapshot = ReferenceRegistry(args.reference_root).snapshot(
        species="human",
        assembly="hg38",
        requirements=(("annotation.gencode", "query_database"),),
    )
    (args.output / "reference_snapshot.json").write_text(
        snapshot.canonical_json() + "\n",
        encoding="utf-8",
    )
    emit({"type": "progress", "stage": "candidate_generation", "progress": 0.5})
    emit(
        {
            "type": "progress",
            "stage": "artifacts",
            "progress": 0.99,
            "details": {"phase": "publishing", "genes_total": 1, "genes_processed": 1},
        }
    )
    emit({"type": "complete"})
    raise SystemExit(0)


if __name__ == "__main__":
    main()
