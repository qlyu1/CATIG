"""Offline transcript annotation import shared by full and TSS-only preparation."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from urllib.parse import unquote


def open_text(path: Path):
    return (
        gzip.open(path, "rt", encoding="utf-8")
        if path.suffix == ".gz"
        else path.open(encoding="utf-8")
    )


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


REQUIRED_ROLES = (
    "human_mane_select_summary",
    "human_refseq_accession_to_ucsc_contig",
    "mouse_refseq_select_annotation",
    "mouse_refseq_accession_to_ucsc_contig",
    "mouse_gene_id_to_ensembl_gene_id_cross_references",
    "mouse_official_canonical_transcript_internal_ids",
    "mouse_transcript_internal_to_stable_ids",
    "ensembl_dump_column_definitions",
    "ensembl_release_and_assembly_metadata",
)


def load_sources(inventory_path: Path) -> tuple[dict, dict[str, Path]]:
    inventory_path = inventory_path.resolve()
    payload = json.loads(inventory_path.read_text())
    if (
        payload.get("kind") != "raw_annotation_download_inventory"
        or payload.get("schema_version") != 1
    ):
        raise ValueError("Unsupported TSS source inventory")
    paths: dict[str, Path] = {}
    for item in payload["sources"]:
        relative = Path(item["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Invalid TSS source path: {item['path']}")
        path = (inventory_path.parent / item["path"]).resolve()
        if not path.is_relative_to(inventory_path.parent) or not path.is_file():
            raise ValueError(f"Invalid TSS source path: {item['path']}")
        if path.stat().st_size != item["size_bytes"] or digest(path) != item["sha256"]:
            raise ValueError(f"TSS source checksum mismatch: {item['path']}")
        if item["role"] in paths:
            raise ValueError(f"Duplicate TSS source role: {item['role']}")
        paths[item["role"]] = path
    if missing := set(REQUIRED_ROLES) - paths.keys():
        raise ValueError(f"Missing TSS source roles: {sorted(missing)}")
    versions = payload["release_metadata"]
    if (
        versions["human_mane"]["assembly"] != "GRCh38"
        or versions["mouse_refseq"]["assembly"] != "GRCm38.p6"
    ):
        raise ValueError("TSS annotation assembly does not match hg38/mm10")
    if (
        versions["mouse_canonical"]["ensembl_release"] != 100
        or versions["mouse_canonical"]["gencode_release"] != "M25"
    ):
        raise ValueError(
            "Mouse canonical metadata must match GENCODE M25 / Ensembl 100"
        )
    return payload, paths


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript("""
        CREATE TABLE transcript_tss_sources (
            species TEXT, source TEXT, assembly TEXT, status TEXT, release TEXT,
            provenance_json TEXT NOT NULL, PRIMARY KEY(species, source, assembly)
        );
        CREATE TABLE transcript_tss (
            species TEXT, assembly TEXT, source TEXT, gene_id TEXT, transcript_id TEXT,
            refseq_transcript_id TEXT, contig TEXT, position_0based INTEGER, strand TEXT,
            mapping_method TEXT, status TEXT
        );
        CREATE INDEX idx_transcript_tss_gene ON transcript_tss(species, assembly, source, gene_id);
        CREATE TABLE transcript_tss_audit (source TEXT, status TEXT, record_count INTEGER);
    """)


def read_aliases(path: Path, expected: str) -> dict[str, tuple[str, int]]:
    aliases = {}
    assembly = None
    with open_text(path) as stream:
        for line in stream:
            if line.startswith("# Assembly name:"):
                assembly = line.split(":", 1)[1].strip()
            if line.startswith("#") or not line.strip():
                continue
            row = line.rstrip().split("\t")
            if len(row) != 10:
                raise ValueError("Invalid assembly report")
            if row[6] != "na" and row[9] != "na":
                value = (row[9], int(row[8]))
                if row[6] in aliases and aliases[row[6]] != value:
                    raise ValueError("Ambiguous chromosome alias")
                aliases[row[6]] = value
    if assembly != expected or not aliases:
        raise ValueError(f"Assembly report must describe {expected}")
    return aliases


def build_catalog(
    connection: sqlite3.Connection,
    inventory: dict,
    paths: dict[str, Path],
    human_gtf: Path,
    indexes: dict[str, Path],
) -> dict[str, dict[str, int]]:
    """Populate a new gene database; callers publish it only after commit/validation."""
    for table in ("transcript_tss_sources", "transcript_tss", "transcript_tss_audit"):
        connection.execute(f"DROP TABLE IF EXISTS {table}")
    initialize(connection)
    sizes = {}
    genes = {}
    for species in ("human", "mouse"):
        with indexes[species].open() as stream:
            sizes[species] = {
                row[0]: int(row[1]) for row in csv.reader(stream, delimiter="\t")
            }
        genes[species] = {
            row[0]: row[1:]
            for row in connection.execute(
                "SELECT gene_id, chrom, strand FROM genes WHERE species=?", (species,)
            )
        }
    versions = inventory["release_metadata"]
    releases = {
        ("human", "mane_select"): versions["human_mane"]["release"],
        ("human", "gencode_canonical"): "GENCODE v48",
        ("mouse", "refseq_select"): versions["mouse_refseq"]["release"],
        ("mouse", "ensembl_canonical"): "Ensembl 100 / GENCODE M25",
    }
    provenance = json.dumps(
        {"release_metadata": versions, "sources": inventory["sources"]}, sort_keys=True
    )
    for (species, source), release in releases.items():
        connection.execute(
            "INSERT INTO transcript_tss_sources VALUES (?,?,?,?,?,?)",
            (
                species,
                source,
                "hg38" if species == "human" else "mm10",
                "ready",
                release,
                provenance,
            ),
        )
    audits: dict[str, Counter] = {source: Counter() for _, source in releases}

    def add(
        species,
        source,
        gene_id,
        transcript_id,
        refseq_id,
        chrom,
        start,
        end,
        strand,
        method,
        status="ready",
    ):
        if not transcript_id or strand not in ("+", "-") or start < 0 or end <= start:
            raise ValueError(f"Malformed transcript annotation in {source}")
        gene_id = gene_id.split(".")[0]
        gene = genes[species].get(gene_id)
        if gene is None:
            audits[source]["gene_not_in_catalog"] += 1
            return
        if chrom not in sizes[species] or end > sizes[species].get(chrom, 0):
            status = "unmapped_contig"
        elif gene != (chrom, strand):
            status = "gene_location_mismatch"
        audits[source][status] += 1
        connection.execute(
            "INSERT INTO transcript_tss VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                species,
                "hg38" if species == "human" else "mm10",
                source,
                gene_id,
                transcript_id,
                refseq_id,
                chrom,
                start if strand == "+" else end - 1,
                strand,
                method,
                status,
            ),
        )

    human_aliases = read_aliases(
        paths["human_refseq_accession_to_ucsc_contig"], "GRCh38.p14"
    )
    with open_text(paths["human_mane_select_summary"]) as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {
            "MANE_status",
            "Ensembl_Gene",
            "Ensembl_nuc",
            "RefSeq_nuc",
            "GRCh38_chr",
            "chr_start",
            "chr_end",
            "chr_strand",
        }
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Invalid MANE summary columns")
        for row in reader:
            if row["MANE_status"] != "MANE Select":
                continue
            chrom, length = human_aliases.get(row["GRCh38_chr"], (row["GRCh38_chr"], 0))
            add(
                "human",
                "mane_select",
                row["Ensembl_Gene"],
                row["Ensembl_nuc"],
                row["RefSeq_nuc"],
                chrom,
                int(row["chr_start"]) - 1,
                int(row["chr_end"]),
                row["chr_strand"],
                "MANE_Ensembl_gene_ID+assembly_report",
                "ready"
                if length == sizes["human"].get(chrom)
                else "assembly_length_mismatch",
            )

    # Preserve repeated GTF tags and original versioned transcript IDs.
    with open_text(human_gtf) as stream:
        for line in stream:
            if line.startswith("#"):
                continue
            row = line.rstrip().split("\t")
            if len(row) != 9 or row[2] != "transcript":
                continue
            attributes = re.findall(r'(\w+) "([^"]*)"', row[8])
            if ("tag", "Ensembl_canonical") not in attributes:
                continue
            attrs = dict(attributes)
            add(
                "human",
                "gencode_canonical",
                attrs["gene_id"],
                attrs["transcript_id"],
                None,
                row[0],
                int(row[3]) - 1,
                int(row[4]),
                row[6],
                "GENCODE_Ensembl_canonical_tag",
            )

    mappings = {}
    with open_text(
        paths["mouse_gene_id_to_ensembl_gene_id_cross_references"]
    ) as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["#tax_id"] == "10090":
                mappings.setdefault(row["GeneID"], set()).update(
                    item.split(":", 1)[1]
                    for item in row["dbXrefs"].split("|")
                    if item.startswith("Ensembl:ENSMUSG")
                )
    mouse_aliases = read_aliases(
        paths["mouse_refseq_accession_to_ucsc_contig"], "GRCm38.p6"
    )
    expected_header = f"#!annotation-source NCBI Mus musculus Updated Annotation Release {versions['mouse_refseq']['release']}"
    headers = set()
    with open_text(paths["mouse_refseq_select_annotation"]) as stream:
        for line in stream:
            if line.startswith("#"):
                headers.add(line.strip())
                continue
            if not {"#!genome-build GRCm38.p6", expected_header}.issubset(headers):
                raise ValueError(
                    "RefSeq GFF assembly/release does not match source metadata"
                )
            row = line.rstrip().split("\t")
            if len(row) != 9:
                raise ValueError("Malformed RefSeq GFF record")
            if row[2] != "mRNA":
                continue
            attrs = {
                k: unquote(v)
                for field in row[8].split(";")
                if "=" in field
                for k, v in [field.split("=", 1)]
            }
            if "RefSeq Select" not in attrs.get("tag", "").split(","):
                continue
            gene_ids = {
                item.split(":", 1)[1]
                for item in attrs.get("Dbxref", "").split(",")
                if item.startswith("GeneID:")
            }
            mapped = set().union(
                *(mappings.get(gene_id, set()) for gene_id in gene_ids)
            )
            if not mapped:
                audits["refseq_select"]["unmapped_gene_id"] += 1
                continue
            chrom, length = mouse_aliases.get(row[0], (row[0], 0))
            status = (
                "ready"
                if len(mapped) == len(gene_ids) == 1
                else "ambiguous_gene_mapping"
            )
            if length != sizes["mouse"].get(chrom):
                status = "assembly_length_mismatch"
            for gene_id in sorted(mapped):
                add(
                    "mouse",
                    "refseq_select",
                    gene_id,
                    attrs["transcript_id"],
                    attrs["transcript_id"],
                    chrom,
                    int(row[3]) - 1,
                    int(row[4]),
                    row[6],
                    "NCBI_GeneID_Ensembl_xref+assembly_report",
                    status,
                )

    # Read the official dump's schema, not positional guesses or longest-transcript heuristics.
    with open_text(paths["ensembl_dump_column_definitions"]) as stream:
        schema = stream.read()

    def table(role, name):
        match = re.search(
            r"CREATE TABLE `" + name + r"` \((.*?)\) ENGINE=", schema, re.DOTALL
        )
        if match is None:
            raise ValueError(f"Missing Ensembl table schema: {name}")
        columns = re.findall(r"^  `([^`]+)`", match[1], re.MULTILINE)
        with open_text(paths[role]) as stream:
            for row in csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
                if len(row) != len(columns):
                    raise ValueError(f"Invalid Ensembl {name} row")
                yield dict(zip(columns, row, strict=True))

    with open_text(paths["ensembl_release_and_assembly_metadata"]) as stream:
        metadata = {row[2]: row[3] for row in csv.reader(stream, delimiter="\t")}
    if (
        metadata.get("schema_version") != "100"
        or metadata.get("assembly.name") != "GRCm38.p6"
    ):
        raise ValueError("Ensembl canonical source must be release 100 / GRCm38.p6")
    transcripts = {
        row["transcript_id"]: row
        for row in table("mouse_transcript_internal_to_stable_ids", "transcript")
    }
    local = {
        row[0]: row[1:]
        for row in connection.execute(
            "SELECT transcript_id, gene_id, chrom, start, end, strand FROM transcripts WHERE species='mouse'"
        )
    }
    for gene in table("mouse_official_canonical_transcript_internal_ids", "gene"):
        if gene["is_current"] != "1" or gene["canonical_transcript_id"] in ("0", "\\N"):
            continue
        transcript = transcripts.get(gene["canonical_transcript_id"])
        if transcript is None or transcript["gene_id"] != gene["gene_id"]:
            raise ValueError("Invalid Ensembl canonical transcript relationship")
        evidence = local.get(transcript["stable_id"])
        if evidence is None:
            audits["ensembl_canonical"]["transcript_not_in_catalog"] += 1
            continue
        gene_id, chrom, start, end, strand = evidence
        expected = (
            gene["stable_id"],
            int(transcript["seq_region_start"]) - 1,
            int(transcript["seq_region_end"]),
            "+" if transcript["seq_region_strand"] == "1" else "-",
        )
        status = (
            "ready"
            if (gene_id, start, end, strand) == expected
            else "transcript_mismatch"
        )
        add(
            "mouse",
            "ensembl_canonical",
            gene["stable_id"],
            transcript["stable_id"] + "." + transcript["version"],
            None,
            chrom,
            start,
            end,
            strand,
            "Ensembl_canonical_transcript_ID+GENCODE_exact_transcript",
            status,
        )

    for source, counts in audits.items():
        if not counts.get("ready"):
            raise ValueError(f"TSS source has no usable records: {source}")
        connection.executemany(
            "INSERT INTO transcript_tss_audit VALUES (?,?,?)",
            ((source, status, count) for status, count in counts.items()),
        )
    return {source: dict(counts) for source, counts in audits.items()}
