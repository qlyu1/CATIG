from __future__ import annotations

import csv
import math
import os
import pickle
import re
import selectors
import subprocess
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from app.design.candidates import GuideCandidate, GuideCandidateSet, RegulatoryGuideContext
from app.design.genome import reverse_complement

CandidateDecision = Literal["selected", "backup", "eligible", "rejected", "not_assessed"]


@dataclass(frozen=True)
class CrispritzResources:
    binary: Path
    pam_definition: Path
    genome_directory: Path
    mismatch_scores: Path
    pam_scores: Path

    def validate(self) -> None:
        if not self.binary.is_file() or not os.access(self.binary, os.X_OK):
            raise FileNotFoundError(f"CRISPRitz binary is unavailable: {self.binary}")
        for path in (self.pam_definition, self.mismatch_scores, self.pam_scores):
            if not path.is_file():
                raise FileNotFoundError(f"CRISPRitz resource is unavailable: {path}")
        if not self.genome_directory.is_dir() or not any(self.genome_directory.glob("*.fa")):
            raise FileNotFoundError(f"CRISPRitz genome is unavailable: {self.genome_directory}")


@dataclass(frozen=True)
class OffTargetSite:
    contig: str
    position_0based: int
    direction: str
    target_sequence: str
    mismatches: int
    cfd_site_score: float


@dataclass(frozen=True)
class GuideSpecificity:
    sequence: str
    site_count: int
    exact_site_count: int
    exact_additional_loci: int
    mismatch_site_counts: tuple[int, ...]
    cfd_risk_sum: float
    cfd_specificity_score: int
    maximum_off_target_cfd: float
    top_off_targets: tuple[OffTargetSite, ...]
    passed: bool


@dataclass(frozen=True)
class CandidateEvaluation:
    candidate: GuideCandidate
    specificity: GuideSpecificity | None
    final_rank_score: float | None
    decision: CandidateDecision
    selection_rank: int | None
    backup_rank: int | None
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class FinalSelection:
    evaluations: tuple[CandidateEvaluation, ...]
    selected: tuple[CandidateEvaluation, ...]
    backups: tuple[CandidateEvaluation, ...]


def run_crispritz(
    candidates: tuple[GuideCandidate, ...],
    resources: CrispritzResources,
    work_directory: Path,
    *,
    mismatches: int = 3,
    threads: int = 4,
    timeout_seconds: int = 86_400,
    on_reference: Callable[[str], None] | None = None,
) -> Path:
    resources.validate()
    if not 0 <= mismatches <= 6:
        raise ValueError("CRISPRitz mismatch count must be between zero and six")
    if not candidates:
        raise ValueError("CRISPRitz requires at least one candidate")

    work_directory = Path(work_directory).resolve()
    work_directory.mkdir(parents=True, exist_ok=True)
    unique_sequences = tuple(dict.fromkeys(candidate.sequence for candidate in candidates))
    guides_path = work_directory / "shortlist.guides.txt"
    guides_path.write_text(
        "".join(f"{sequence}NNN\n" for sequence in unique_sequences),
        encoding="ascii",
    )
    output_prefix = "crispritz_shortlist"
    log_path = work_directory / "crispritz.log"
    command = [
        str(resources.binary),
        f"{resources.genome_directory.resolve()}/",
        str(resources.pam_definition),
        str(guides_path),
        str(mismatches),
        output_prefix,
        str(max(1, threads)),
        "r",
        "1",
    ]
    try:
        returncode = _run_logged_command(command, work_directory, log_path, timeout_seconds, on_reference=on_reference)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("CRISPRitz exceeded its execution timeout") from error
    if returncode != 0:
        raise RuntimeError(f"CRISPRitz exited with code {returncode}")
    target_path = work_directory / f"{output_prefix}.targets.txt"
    if not target_path.is_file():
        raise RuntimeError("CRISPRitz completed without a target file")
    return target_path


def _run_logged_command(
    command: list[str], directory: Path, log_path: Path, timeout_seconds: float,
    *, on_reference: Callable[[str], None] | None = None,
) -> int:
    """Drain native tool output with a bounded log, without buffering full stdout."""
    deadline = time.monotonic() + timeout_seconds
    tail = bytearray()
    pending_line = b""
    # This is a START marker, not a completed-work percentage. Unknown output stays in the log.
    reference_pattern = re.compile(rb"ANALYZING CHROMOSOME ([A-Za-z0-9_.:-]{1,128}) \(Total progress: [0-9.]+%\)")
    with (
        log_path.open("wb") as log,
        selectors.DefaultSelector() as selector,
        subprocess.Popen(
            command, cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        ) as process,
    ):
        assert process.stdout is not None
        selector.register(process.stdout, selectors.EVENT_READ)
        try:
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout_seconds)
                for key, _ in selector.select(timeout=remaining):
                    chunk = os.read(key.fd, 8192)
                    if not chunk:
                        selector.unregister(key.fd)
                        break
                    if on_reference is not None:
                        pending_line += chunk
                        while b"\n" in pending_line:
                            line, pending_line = pending_line.split(b"\n", 1)
                            match = reference_pattern.fullmatch(line.rstrip(b"\r"))
                            if match:
                                on_reference(match[1].decode("ascii"))
                        # Bound unterminated or unrelated native output independently of the log tail.
                        if len(pending_line) > 1024:
                            pending_line = pending_line[-1024:]
                    tail.extend(chunk)
                    del tail[: max(0, len(tail) - 32 * 1024)]
                    log.seek(0)
                    log.write(tail)
                    log.truncate()
                    log.flush()
            return process.wait(timeout=max(0, deadline - time.monotonic()))
        except BaseException:
            process.kill()
            process.wait()
            raise


def score_crispritz_targets(
    target_path: Path,
    resources: CrispritzResources,
    expected_sequences: tuple[str, ...],
    *,
    mismatches: int = 3,
    maximum_file_bytes: int = 2_000_000_000,
    maximum_rows: int = 5_000_000,
) -> dict[str, GuideSpecificity]:
    if target_path.stat().st_size > maximum_file_bytes:
        raise RuntimeError("CRISPRitz target file exceeds the configured size limit")
    mismatch_scores = _load_score_map(resources.mismatch_scores, maximum_entries=10_000)
    pam_scores = _load_score_map(resources.pam_scores, maximum_entries=1_000)
    expected = set(expected_sequences)
    sites_by_guide: dict[str, list[OffTargetSite]] = defaultdict(list)
    with target_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required_fields = {"crRNA", "DNA", "Chromosome", "Position", "Direction", "Mismatches"}
        if reader.fieldnames is None or not required_fields.issubset(reader.fieldnames):
            raise RuntimeError("CRISPRitz target file has an unsupported schema")
        for row_count, row in enumerate(reader, start=1):
            if row_count > maximum_rows:
                raise RuntimeError("CRISPRitz target file exceeds the configured row limit")
            guide = row["crRNA"][:20].upper()
            if guide not in expected:
                raise RuntimeError("CRISPRitz returned an unexpected guide sequence")
            dna = row["DNA"].upper()
            if len(dna) < 23:
                raise RuntimeError("CRISPRitz returned an invalid target sequence")
            mismatch_count = int(row["Mismatches"])
            if not 0 <= mismatch_count <= mismatches:
                raise RuntimeError("CRISPRitz returned an invalid mismatch count")
            site_score = cfd_site_score(
                guide,
                dna[:20],
                dna[-2:],
                mismatch_scores,
                pam_scores,
            )
            sites_by_guide[guide].append(
                OffTargetSite(
                    contig=row["Chromosome"],
                    position_0based=int(row["Position"]),
                    direction=row["Direction"],
                    target_sequence=dna,
                    mismatches=mismatch_count,
                    cfd_site_score=round(site_score, 8),
                )
            )

    return {
        sequence: _summarize_specificity(
            sequence,
            sites_by_guide.get(sequence, []),
            mismatches=mismatches,
        )
        for sequence in expected_sequences
    }


def cfd_site_score(
    guide: str,
    target: str,
    pam: str,
    mismatch_scores: dict[str, float],
    pam_scores: dict[str, float],
) -> float:
    if len(guide) != 20 or len(target) != 20:
        raise ValueError("CFD scoring requires 20-base guide and target sequences")
    score = 1.0
    guide_rna = guide.upper().replace("T", "U")
    target_rna = target.upper().replace("T", "U")
    for position, (guide_base, target_base) in enumerate(
        zip(guide_rna, target_rna, strict=True),
        start=1,
    ):
        if guide_base == target_base:
            continue
        complement = reverse_complement(target_base).replace("T", "U")
        score *= mismatch_scores.get(f"r{guide_base}:d{complement},{position}", 1.0)
    return score * pam_scores.get(pam.upper(), 0.0)


def finalize_selection(
    candidate_set: GuideCandidateSet,
    specificity_by_sequence: dict[str, GuideSpecificity],
    *,
    guides_per_gene: int,
    minimum_spacing: int = 20,
    excluded_sequences: frozenset[str] = frozenset(),
) -> FinalSelection:
    evaluated: list[CandidateEvaluation] = []
    ranked_eligible: list[CandidateEvaluation] = []
    for candidate in candidate_set.candidates:
        specificity = specificity_by_sequence.get(candidate.sequence)
        if not candidate.hard_filter_pass:
            evaluated.append(CandidateEvaluation(candidate, None, None, "rejected", None, None, candidate.reason_codes))
            continue
        if candidate.shortlist_rank is None:
            evaluated.append(
                CandidateEvaluation(
                    candidate=candidate,
                    specificity=None,
                    final_rank_score=None,
                    decision="not_assessed",
                    selection_rank=None,
                    backup_rank=None,
                    reason_codes=candidate.reason_codes,
                )
            )
            continue
        if specificity is None:
            raise RuntimeError(f"specificity result is missing for {candidate.id}")
        final_score = round(
            0.75 * candidate.local_rank_score + 0.25 * (specificity.cfd_specificity_score / 100.0),
            6,
        )
        reasons = candidate.reason_codes
        decision: CandidateDecision = "eligible"
        if not specificity.passed:
            failure_code = "ON_TARGET_LOCUS_MISSING" if specificity.exact_site_count == 0 else "ADDITIONAL_EXACT_LOCUS"
            reasons = (*reasons, failure_code)
            decision = "rejected"
        if candidate.sequence in excluded_sequences:
            reasons = (*reasons, "LIBRARY_DUPLICATE_SEQUENCE")
            decision = "rejected"
        evaluation = CandidateEvaluation(
            candidate=candidate,
            specificity=specificity,
            final_rank_score=final_score,
            decision=decision,
            selection_rank=None,
            backup_rank=None,
            reason_codes=reasons,
        )
        evaluated.append(evaluation)
        if decision == "eligible":
            ranked_eligible.append(evaluation)

    ranked_eligible.sort(
        key=lambda item: (
            isinstance(item.candidate.targeting_context, RegulatoryGuideContext)
            and item.candidate.targeting_context.window_class == "rescue",
            -cast(float, item.final_rank_score),
            item.candidate.local_rank,
            item.candidate.id,
        )
    )
    selected_ids: dict[str, int] = {}
    selected_evaluations: list[CandidateEvaluation] = []
    for evaluation in ranked_eligible:
        candidate = evaluation.candidate
        if any(candidate.sequence == selected.candidate.sequence for selected in selected_evaluations):
            continue
        if any(
            candidate.contig == selected.candidate.contig
            and abs(candidate.cut_position_0based - selected.candidate.cut_position_0based) < minimum_spacing
            for selected in selected_evaluations
        ):
            continue
        rank = len(selected_evaluations) + 1
        selected_ids[candidate.id] = rank
        selected_evaluations.append(
            CandidateEvaluation(
                candidate=candidate,
                specificity=evaluation.specificity,
                final_rank_score=evaluation.final_rank_score,
                decision="selected",
                selection_rank=rank,
                backup_rank=None,
                reason_codes=evaluation.reason_codes,
            )
        )
        if rank >= guides_per_gene:
            break

    backup_ids = {
        evaluation.candidate.id: rank
        for rank, evaluation in enumerate(
            (evaluation for evaluation in ranked_eligible if evaluation.candidate.id not in selected_ids),
            start=1,
        )
        if rank <= guides_per_gene
    }
    final_evaluations = tuple(
        CandidateEvaluation(
            candidate=evaluation.candidate,
            specificity=evaluation.specificity,
            final_rank_score=evaluation.final_rank_score,
            decision=(
                "selected"
                if evaluation.candidate.id in selected_ids
                else "backup"
                if evaluation.candidate.id in backup_ids
                else evaluation.decision
            ),
            selection_rank=selected_ids.get(evaluation.candidate.id),
            backup_rank=backup_ids.get(evaluation.candidate.id),
            reason_codes=evaluation.reason_codes,
        )
        for evaluation in evaluated
    )
    selected = tuple(
        sorted(
            (evaluation for evaluation in final_evaluations if evaluation.decision == "selected"),
            key=lambda evaluation: cast(int, evaluation.selection_rank),
        )
    )
    backups = tuple(
        sorted(
            (evaluation for evaluation in final_evaluations if evaluation.decision == "backup"),
            key=lambda evaluation: cast(int, evaluation.backup_rank),
        )
    )
    return FinalSelection(final_evaluations, selected, backups)


def _load_score_map(path: Path, *, maximum_entries: int) -> dict[str, float]:
    with path.open("rb") as handle:
        # The deployment manifest pins this trusted local CRISPRitz parameter file.
        payload = pickle.load(handle)
    if not isinstance(payload, dict) or len(payload) > maximum_entries:
        raise RuntimeError("CFD parameter file has an unsupported structure")
    result: dict[str, float] = {}
    for key, value in payload.items():
        if not isinstance(key, str) or not isinstance(value, int | float):
            raise RuntimeError("CFD parameter file contains invalid values")
        numeric = float(value)
        if not math.isfinite(numeric) or numeric < 0:
            raise RuntimeError("CFD parameter file contains an invalid score")
        result[key] = numeric
    return result


def _summarize_specificity(
    sequence: str,
    sites: list[OffTargetSite],
    *,
    mismatches: int,
) -> GuideSpecificity:
    exact_sites = sum(site.mismatches == 0 for site in sites)
    mismatch_counts = tuple(
        sum(site.mismatches == mismatch_count for site in sites) for mismatch_count in range(mismatches + 1)
    )
    exact_scores = sorted(
        (site.cfd_site_score for site in sites if site.mismatches == 0),
        reverse=True,
    )
    intended_score = exact_scores[0] if exact_scores else 0.0
    # Native parallel searches may emit the same hit set in different orders.
    risk_sum = max(0.0, math.fsum(site.cfd_site_score for site in sites) - intended_score)
    specificity = round((100.0 / (100.0 + risk_sum)) * 100.0) if risk_sum else 100
    off_target_sites = sorted(
        (site for site in sites if site.mismatches > 0),
        key=lambda site: (
            -site.cfd_site_score, site.contig, site.position_0based,
            site.direction, site.target_sequence, site.mismatches,
        ),
    )
    return GuideSpecificity(
        sequence=sequence,
        site_count=max(0, len(sites) - (1 if exact_sites else 0)),
        exact_site_count=exact_sites,
        exact_additional_loci=max(0, exact_sites - 1),
        mismatch_site_counts=mismatch_counts,
        cfd_risk_sum=round(risk_sum, 8),
        cfd_specificity_score=int(specificity),
        maximum_off_target_cfd=(round(off_target_sites[0].cfd_site_score, 8) if off_target_sites else 0.0),
        top_off_targets=tuple(off_target_sites[:10]),
        passed=exact_sites == 1,
    )
