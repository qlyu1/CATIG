from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Literal, NoReturn, cast

from app.design.models import CrisprMode, DesignSpecification
from app.design.native.build import prepare_binary
from app.design.pipeline import PipelineResources, run_design_pipeline
from app.design.registry import MODE_REGISTRY
from app.resources import ReferenceRegistry
from app.settings import Settings

COMMON_PIPELINE_RESOURCES = (
    ("annotation.gencode", "query_database"),
    ("offtarget.crispritz.2-6-6", "search_binary"),
    ("offtarget.crispritz.2-6-6", "tool_distribution"),
    ("offtarget.crispritz.2-6-6", "pam_definition"),
    ("offtarget.crispritz.2-6-6", "cfd_mismatch_parameters"),
    ("offtarget.crispritz.2-6-6", "cfd_pam_parameters"),
)
REGULATORY_PIPELINE_RESOURCES = (("expression.fantom5", "query_database"),)


def pipeline_resource_requirements(
    species: str,
    mode: CrisprMode,
) -> tuple[tuple[str, str], ...]:
    if species not in {"human", "mouse"}:
        raise ValueError("unsupported species for pipeline resources")
    mode_definition = MODE_REGISTRY.get(mode)
    assembly = "hg38" if species == "human" else "mm10"
    requirements = (
        *COMMON_PIPELINE_RESOURCES,
        (f"genome.{species}.{assembly}", "fasta"),
        (f"genome.{species}.{assembly}", "fai"),
        ("offtarget.crispritz.2-6-6", f"{species}_search_genome"),
    )
    if not mode_definition.requires_expression_context:
        return requirements
    return (
        *requirements,
        *REGULATORY_PIPELINE_RESOURCES,
        ("expression.fantom5", f"{species}_tpm_matrix"),
    )


def emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, separators=(",", ":")), flush=True)


def run(
    input_path: Path,
    output_directory: Path,
    reference_root: Path,
    *,
    task_id: str,
    reference_release_id: str,
    threads: int,
    timeout_seconds: int,
) -> None:
    specification = DesignSpecification.model_validate_json(input_path.read_text(encoding="utf-8"))
    registry = ReferenceRegistry(reference_root)
    manifest = registry.load()
    if manifest.release_id != reference_release_id:
        raise RuntimeError("the task reference release is unavailable")
    species = specification.organism.species.value
    assembly = specification.organism.assembly.value
    snapshot = registry.snapshot(
        species=cast(Literal["human", "mouse"], species),
        assembly=cast(Literal["hg38", "mm10"], assembly),
        requirements=pipeline_resource_requirements(species, specification.experiment.mode),
    )

    is_regulatory = specification.experiment.mode is not CrisprMode.CRISPR_KO
    resources = PipelineResources(
        gene_catalog=registry.file_for("annotation.gencode", "query_database"),
        fantom_catalog=(registry.file_for("expression.fantom5", "query_database") if is_regulatory else None),
        human_expression_matrix=(
            registry.file_for("expression.fantom5", "human_tpm_matrix") if is_regulatory else None
        ),
        mouse_expression_matrix=(
            registry.file_for("expression.fantom5", "mouse_tpm_matrix") if is_regulatory else None
        ),
        human_fasta=registry.file_for("genome.human.hg38", "fasta"),
        human_fasta_index=registry.file_for("genome.human.hg38", "fai"),
        mouse_fasta=registry.file_for("genome.mouse.mm10", "fasta"),
        mouse_fasta_index=registry.file_for("genome.mouse.mm10", "fai"),
        crispritz_binary=prepare_binary(
            registry.file_for("offtarget.crispritz.2-6-6", "search_binary").parent / "CRISPRofiler",
            Settings().runtime_dir / "native",
        ),
        crispritz_pam_definition=registry.file_for(
            "offtarget.crispritz.2-6-6",
            "pam_definition",
        ),
        crispritz_mismatch_scores=registry.file_for(
            "offtarget.crispritz.2-6-6",
            "cfd_mismatch_parameters",
        ),
        crispritz_pam_scores=registry.file_for(
            "offtarget.crispritz.2-6-6",
            "cfd_pam_parameters",
        ),
        crispritz_human_genome=registry.directory_for(
            "offtarget.crispritz.2-6-6",
            "human_search_genome",
        ),
        crispritz_mouse_genome=registry.directory_for(
            "offtarget.crispritz.2-6-6",
            "mouse_search_genome",
        ),
    )
    run_design_pipeline(
        specification,
        task_id=task_id,
        reference_release_id=reference_release_id,
        resources=resources,
        output_directory=output_directory,
        threads=threads,
        timeout_seconds=timeout_seconds,
        progress=lambda stage, value, details: emit(
            {"type": "progress", "stage": stage, "progress": value, "details": details.model_dump(mode="json")}
        ),
    )
    snapshot_path = output_directory / "reference_snapshot.json"
    temporary_snapshot_path = output_directory / ".reference_snapshot.tmp"
    temporary_snapshot_path.write_text(snapshot.canonical_json() + "\n", encoding="utf-8")
    temporary_snapshot_path.replace(snapshot_path)
    emit({"type": "complete"})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Execute one versioned sgRNA design task")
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
    run(
        args.input,
        args.output,
        args.reference_root,
        task_id=args.task_id,
        reference_release_id=args.reference_release,
        threads=args.threads,
        timeout_seconds=args.timeout_seconds,
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
