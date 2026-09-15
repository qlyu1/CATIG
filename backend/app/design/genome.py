from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FaiRecord:
    contig: str
    length: int
    offset: int
    line_bases: int
    line_width: int


class IndexedFasta:
    """Minimal read-only random access for an immutable FASTA and its .fai index."""

    def __init__(self, fasta_path: Path, index_path: Path | None = None):
        self.fasta_path = Path(fasta_path).resolve()
        self.index_path = Path(index_path or f"{self.fasta_path}.fai").resolve()
        if not self.fasta_path.is_file():
            raise FileNotFoundError(f"reference FASTA is unavailable: {self.fasta_path}")
        if not self.index_path.is_file():
            raise FileNotFoundError(f"reference FASTA index is unavailable: {self.index_path}")
        self.records = self._load_index()

    def fetch(self, contig: str, start_0based: int, end_0based: int) -> str:
        record = self.records.get(contig)
        if record is None:
            raise KeyError(f"contig is absent from the FASTA index: {contig}")
        start = max(0, int(start_0based))
        end = min(record.length, int(end_0based))
        if start >= end:
            return ""

        byte_start = record.offset + (start // record.line_bases) * record.line_width + (start % record.line_bases)
        base_count = end - start
        lines_spanned = ((start % record.line_bases) + base_count + record.line_bases - 1) // record.line_bases
        byte_count = base_count + lines_spanned * (record.line_width - record.line_bases)
        with self.fasta_path.open("rb") as handle:
            handle.seek(byte_start)
            raw = handle.read(byte_count)
        sequence = re.sub(rb"[\r\n]", b"", raw).decode("ascii").upper()
        return sequence[:base_count]

    def _load_index(self) -> dict[str, FaiRecord]:
        records: dict[str, FaiRecord] = {}
        with self.index_path.open(encoding="ascii") as handle:
            for line in handle:
                if not line.strip():
                    continue
                fields = line.rstrip("\n").split("\t")
                if len(fields) < 5:
                    raise ValueError("FASTA index row has fewer than five fields")
                contig, length, offset, line_bases, line_width = fields[:5]
                record = FaiRecord(
                    contig=contig,
                    length=int(length),
                    offset=int(offset),
                    line_bases=int(line_bases),
                    line_width=int(line_width),
                )
                if record.length < 0 or record.line_bases <= 0 or record.line_width < record.line_bases:
                    raise ValueError("FASTA index contains invalid dimensions")
                if contig in records:
                    raise ValueError(f"FASTA index contains duplicate contig: {contig}")
                records[contig] = record
        if not records:
            raise ValueError("FASTA index is empty")
        return records


def reverse_complement(sequence: str) -> str:
    return sequence.upper().translate(str.maketrans("ACGTN", "TGCAN"))[::-1]
