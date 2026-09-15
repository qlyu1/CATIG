"""Strict, shared validation for user-supplied BED6 TSS intervals."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BedTss:
    contig: str
    start: int
    end: int
    name: str
    strand: str


def parse_tss_bed(text: str) -> tuple[BedTss, ...]:
    records = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 6 or fields[5] not in ("+", "-"):
            raise ValueError(f"BED line {number} requires six columns and an explicit + or - strand")
        try:
            start, end = int(fields[1]), int(fields[2])
        except ValueError as error:
            raise ValueError(f"BED line {number} has invalid coordinates") from error
        if start < 0 or end <= start:
            raise ValueError(f"BED line {number} has an invalid interval")
        records.append(BedTss(fields[0], start, end, fields[3], fields[5]))
    if not 1 <= len(records) <= 5000:
        raise ValueError("Custom TSS BED must contain 1-5000 records")
    return tuple(records)


def validate_bed_coordinates(text: str, contig_lengths: dict[str, int]) -> None:
    for record in parse_tss_bed(text):
        if record.contig not in contig_lengths or record.end > contig_lengths[record.contig]:
            raise ValueError(f"Custom TSS interval is outside the selected assembly: {record.contig}")
