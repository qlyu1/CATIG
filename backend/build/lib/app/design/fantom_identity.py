"""Bounded, grouped explanations of unresolved FANTOM gene associations."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

ConflictReason = Literal["multiple_genes", "chromosome_mismatch", "strand_mismatch", "unresolved"]
MAX_EXAMPLES = 2
MAX_GENES = 4


@dataclass(frozen=True)
class FantomConflictGene:
    gene_id: str
    gene_symbol: str
    chrom: str
    strand: str
    matched_by: tuple[str, ...]


@dataclass(frozen=True)
class FantomConflictExample:
    peak_id: str
    assembly: str | None
    chrom: str | None
    position_0based: int | None
    strand: str | None
    genes: tuple[FantomConflictGene, ...]
    total_genes: int


@dataclass(frozen=True)
class FantomIdentityConflict:
    reason: ConflictReason
    peak_count: int
    examples: tuple[FantomConflictExample, ...] = ()


def describe_identity_conflicts(
    connection: sqlite3.Connection, species: str, gene_id: str, ambiguous_count: int,
) -> tuple[FantomIdentityConflict, ...]:
    """Read details only for blocked genes; at most two examples per reason."""
    unavailable = (FantomIdentityConflict("unresolved", ambiguous_count),)
    if not connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fantom_identity_audit'"
    ).fetchone():
        return unavailable
    gene = connection.execute(
        "SELECT chrom,strand FROM genes WHERE species=? AND gene_id=?", (species, gene_id),
    ).fetchone()
    if gene is None:
        return unavailable
    counts: dict[ConflictReason, int] = defaultdict(int)
    examples: dict[ConflictReason, list[FantomConflictExample]] = defaultdict(list)
    rows = connection.execute(
        "SELECT b.peak_id,a.resolution,a.evidence_json FROM fantom_gene_peaks b "
        "LEFT JOIN fantom_identity_audit a ON a.species=b.species AND a.peak_id=b.peak_id "
        "WHERE b.species=? AND b.gene_id=? AND b.status='ambiguous' ORDER BY b.peak_id",
        (species, gene_id),
    )
    for peak_id, resolution, payload in rows:
        try:
            evidence = json.loads(payload or "{}")
            target = evidence.get("target", {})
            matches = evidence.get("matches", {})
            candidates = set().union(*matches.values())
            reason: ConflictReason = "unresolved"
            if resolution == "coordinate_conflict":
                if target.get("chrom") and target["chrom"] != gene[0]:
                    reason = "chromosome_mismatch"
                elif target.get("strand") in ("+", "-") and target["strand"] != gene[1]:
                    reason = "strand_mismatch"
            elif len(candidates) > 1:
                reason = "multiple_genes"
            counts[reason] += 1
            if reason == "unresolved" or len(examples[reason]) >= MAX_EXAMPLES:
                continue
            # The requested gene comes first; the total remains explicit when capped.
            selected = sorted(candidates, key=lambda value: (value != gene_id, value))[:MAX_GENES]
            genes = []
            for candidate in selected:
                row = connection.execute(
                    "SELECT gene_id,gene_symbol,chrom,strand FROM genes WHERE species=? AND gene_id=?",
                    (species, candidate),
                ).fetchone()
                if row:
                    genes.append(FantomConflictGene(
                        gene_id=row[0], gene_symbol=row[1], chrom=row[2], strand=row[3],
                        matched_by=tuple(sorted(key for key, values in matches.items() if candidate in values)),
                    ))
            examples[reason].append(FantomConflictExample(
                peak_id=peak_id, assembly=target.get("build"), chrom=target.get("chrom"),
                position_0based=target.get("start"), strand=target.get("strand"),
                genes=tuple(genes), total_genes=len(candidates),
            ))
        except (ValueError, TypeError, AttributeError):
            # Missing/malformed audit evidence must not fabricate a specific cause.
            return unavailable
    return tuple(FantomIdentityConflict(reason, counts[reason], tuple(examples[reason])) for reason in sorted(counts))
