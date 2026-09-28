from __future__ import annotations

import csv
import math
import os
import pickle
import re
import selectors
import subprocess
import time
from bisect import insort
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.design.candidates import GuideCandidate, GuideCandidateSet
from app.design.genome import reverse_complement
from app.design.profile import MINIMUM_CFD_SCORE, MINIMUM_MIT_SCORE, SELECTION_POLICY_ID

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
    mit_site_score: float = 0.0


@dataclass(frozen=True)
class GuideSpecificity:
    sequence: str
    site_count: int
    exact_site_count: int
    exact_additional_loci: int
    mismatch_site_counts: tuple[int, ...]
    cfd_risk_sum: float
    cfd_specificity_score: float
    maximum_off_target_cfd: float
    top_off_targets: tuple[OffTargetSite, ...]
    passed: bool
    mit_risk_sum: float = 0.0
    mit_specificity_score: float = 0.0
    maximum_off_target_mit: float = 0.0


@dataclass(frozen=True)
class CandidateEvaluation:
    candidate: GuideCandidate
    specificity: GuideSpecificity | None
    final_rank_score: float | None
    decision: CandidateDecision
    selection_rank: int | None
    backup_rank: int | None
    reason_codes: tuple[str, ...]
    qc_passed: bool | None = None
    final_selection_phase: str | None = None
    stage_b_bin_id: str | None = None


@dataclass(frozen=True)
class SelectionAudit:
    selection_strategy: str = SELECTION_POLICY_ID
    candidate_pool_count: int = 0
    qc_passing_candidate_count: int = 0
    qc_passing_bin_count: int = 0
    selected_unique_bin_count: int = 0
    selected_bin_ids: tuple[str, ...] = ()
    bin_coverage_fraction: float | None = None
    bin_rank_2_used_count: int = 0
    diverse_bin_count: int = 0
    bin_backfill_count: int = 0
    cds_selected_count: int = 0
    unfilled_quota: int = 0
    exclusion_counts: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class FinalSelection:
    evaluations: tuple[CandidateEvaluation, ...]
    selected: tuple[CandidateEvaluation, ...]
    backups: tuple[CandidateEvaluation, ...]
    audit: SelectionAudit | None = None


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
    command: list[str],
    directory: Path,
    log_path: Path,
    timeout_seconds: float,
    *,
    on_reference: Callable[[str], None] | None = None,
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
    maximum_file_bytes: int | None = None,
    maximum_rows: int | None = None,
) -> dict[str, GuideSpecificity]:
    """Score the entire file with bounded per-guide state; explicit caps fail closed."""
    if maximum_file_bytes is not None and target_path.stat().st_size > maximum_file_bytes:
        raise RuntimeError("CRISPRitz target file exceeds the configured size limit")
    mismatch_scores = _load_score_map(resources.mismatch_scores, maximum_entries=10_000)
    pam_scores = _load_score_map(resources.pam_scores, maximum_entries=1_000)
    expected = set(expected_sequences)
    summaries = {sequence: _SpecificityAccumulator(mismatches) for sequence in expected}
    with target_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required_fields = {"crRNA", "DNA", "Chromosome", "Position", "Direction", "Mismatches"}
        if reader.fieldnames is None or not required_fields.issubset(reader.fieldnames):
            raise RuntimeError("CRISPRitz target file has an unsupported schema")
        for row_count, row in enumerate(reader, start=1):
            if maximum_rows is not None and row_count > maximum_rows:
                raise RuntimeError("CRISPRitz target file exceeds the configured row limit")
            if None in row or any(row.get(key) is None for key in required_fields):
                raise RuntimeError(f"CRISPRitz returned an incomplete or malformed row at line {row_count + 1}")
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
            summaries[guide].add(
                OffTargetSite(
                    contig=row["Chromosome"],
                    position_0based=int(row["Position"]),
                    direction=row["Direction"],
                    target_sequence=dna,
                    mismatches=mismatch_count,
                    cfd_site_score=site_score,
                    mit_site_score=mit_site_score(guide, dna[:20]),
                )
            )

    return {
        sequence: summaries[sequence].finish(sequence)
        for sequence in expected_sequences
    }


class _AccurateSum:
    """Non-overlapping float partials, rounded only at the final math.fsum.

    Error-free two-sum preserves small risks beside large totals. For finite,
    nonnegative scores the expansion is bounded by float precision/exponent
    range, not by the number of hits. Ordinary += or per-chunk sums lose this.
    """

    def __init__(self) -> None:
        self.partials: list[float] = []

    def add(self, value: float) -> None:
        if not math.isfinite(value) or value < 0:
            raise RuntimeError("CRISPRitz scoring produced an invalid risk value")
        index = 0
        for partial in self.partials:
            if abs(value) < abs(partial):
                value, partial = partial, value
            high = value + partial
            low = partial - (high - value)
            if low:
                self.partials[index] = low
                index += 1
            value = high
        self.partials[index:] = [value] if value else []

    def total(self) -> float:
        return math.fsum(self.partials)


def _site_order(site: OffTargetSite) -> tuple[float, str, int, str, str, int]:
    return (-site.cfd_site_score, site.contig, site.position_0based,
            site.direction, site.target_sequence, site.mismatches)


class _SpecificityAccumulator:
    """All hits affect scores/counts; only the display evidence is limited to ten."""

    def __init__(self, mismatches: int) -> None:
        self.counts = [0] * (mismatches + 1)
        self.cfd = _AccurateSum()
        self.mit = _AccurateSum()
        self.intended_cfd = 0.0
        self.intended_mit = 0.0
        self.maximum_mit = 0.0
        self.top: list[OffTargetSite] = []

    def add(self, site: OffTargetSite) -> None:
        self.counts[site.mismatches] += 1
        self.cfd.add(site.cfd_site_score)
        self.mit.add(site.mit_site_score)
        if site.mismatches == 0:
            self.intended_cfd = max(self.intended_cfd, site.cfd_site_score)
            self.intended_mit = max(self.intended_mit, site.mit_site_score)
        else:
            self.maximum_mit = max(self.maximum_mit, site.mit_site_score)
            if len(self.top) < 10 or _site_order(site) < _site_order(self.top[-1]):
                insort(self.top, site, key=_site_order)
                del self.top[10:]

    def finish(self, sequence: str) -> GuideSpecificity:
        exact = self.counts[0]
        risk = max(0.0, self.cfd.total() - self.intended_cfd)
        mit_risk = max(0.0, (self.mit.total() - self.intended_mit) / 100.0)
        cfd_specificity = 100.0 / (1.0 + risk)
        mit_specificity = 100.0 / (1.0 + mit_risk)
        return GuideSpecificity(
            sequence=sequence,
            site_count=max(0, sum(self.counts) - bool(exact)),
            exact_site_count=exact,
            exact_additional_loci=max(0, exact - 1),
            mismatch_site_counts=tuple(self.counts),
            cfd_risk_sum=risk,
            cfd_specificity_score=cfd_specificity,
            maximum_off_target_cfd=self.top[0].cfd_site_score if self.top else 0.0,
            top_off_targets=tuple(self.top),
            passed=exact == 1 and cfd_specificity >= MINIMUM_CFD_SCORE and mit_specificity >= MINIMUM_MIT_SCORE,
            mit_risk_sum=mit_risk,
            mit_specificity_score=mit_specificity,
            maximum_off_target_mit=self.maximum_mit,
        )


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
    """Single-gene convenience entry; uses the same global selection rules."""
    from app.design.selection import select_library

    return select_library(
        (candidate_set,),
        specificity_by_sequence,
        guides_per_gene=guides_per_gene,
        minimum_spacing=minimum_spacing,
        excluded_sequences=excluded_sequences,
    )[0]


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


# Hsu et al. (2013), 5' -> 3' spacer positions; position 20 is PAM-proximal.
# Formula/weights follow ContextTSS Stage B v1.3.0 (Qing Lyu).
MIT_MISMATCH_POSITION_PENALTIES = (
    0.0,
    0.0,
    0.014,
    0.0,
    0.0,
    0.395,
    0.317,
    0.0,
    0.389,
    0.079,
    0.445,
    0.508,
    0.613,
    0.851,
    0.732,
    0.828,
    0.615,
    0.804,
    0.685,
    0.583,
)


def mit_site_score(guide: str, target: str) -> float:
    guide, target = guide.upper().replace("U", "T"), target.upper().replace("U", "T")
    if len(guide) != 20 or len(target) != 20 or set(guide + target) - set("ACGTRYSWKMBDHVN"):
        raise ValueError("MIT scoring requires 20-base IUPAC sequences")
    # Preserve the reference Stage B literal mismatch rule, including ambiguous
    # bases emitted by CRISPRitz. This is not an allele-expanded risk estimate.
    positions = [i for i, (a, b) in enumerate(zip(guide, target, strict=True)) if a != b]
    count = len(positions)
    if count == 0:
        return 100.0
    position_score = math.prod(1 - MIT_MISMATCH_POSITION_PENALTIES[i] for i in positions)
    mean_spacing = (positions[-1] - positions[0]) / (count - 1) if count > 1 else 19.0
    spacing_score = 1 / (1 + 4 * (19 - mean_spacing) / 19)
    return 100 * position_score * spacing_score / count**2


def _summarize_specificity(
    sequence: str,
    sites: list[OffTargetSite],
    *,
    mismatches: int,
) -> GuideSpecificity:
    accumulator = _SpecificityAccumulator(mismatches)
    for site in sites:
        accumulator.add(site)
    return accumulator.finish(sequence)
