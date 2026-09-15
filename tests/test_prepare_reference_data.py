from __future__ import annotations

import gzip
import json
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

from scripts.prepare_reference_data import (
    CRISPRITZ_LAUNCHER,
    build,
    build_parser,
    ensure_crispritz_launcher,
)
from scripts.verify_reference_data import verify_manifest


class ReferenceDataBuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.raw = self.root / "raw"
        self.output = self.root / "reference-data"
        self._write_inputs()

    def _write_inputs(self) -> None:
        annotations = self.raw / "annotations"
        genomes = self.raw / "genomes"
        liftover = self.raw / "liftover"
        crispritz = self.raw / "crispritz" / "2.6.6"
        for directory in (annotations, genomes, liftover, crispritz):
            directory.mkdir(parents=True, exist_ok=True)

        gtf = (
            "##tiny fixture\n"
            'chr1\tfixture\tgene\t1\t20\t.\t+\t.\tgene_id "GENE1.1"; '
            'gene_name "GENE1"; gene_type "protein_coding";\n'
            'chr1\tfixture\ttranscript\t1\t20\t.\t+\t.\tgene_id "GENE1.1"; '
            'gene_name "GENE1"; transcript_id "TX1.1"; '
            'transcript_type "protein_coding";\n'
            'chr1\tfixture\tCDS\t2\t10\t.\t+\t0\tgene_id "GENE1.1"; '
            'gene_name "GENE1"; transcript_id "TX1.1"; exon_number "1"; '
            'protein_id "PROT1.1";\n'
        )
        (annotations / "gencode.v48.annotation.gtf").write_text(gtf, encoding="utf-8")
        with gzip.open(
            annotations / "gencode.vM25.annotation.gtf.gz", "wt", encoding="utf-8"
        ) as handle:
            handle.write(
                gtf.replace("GENE1", "MGENE1")
                .replace("TX1", "MTX1")
                .replace("PROT1", "MPROT1")
            )

        # Exercise both compressed and uncompressed FASTA input paths.
        with gzip.open(genomes / "hg38.fa.gz", "wt", encoding="ascii") as handle:
            handle.write(">chr1\nACGTACGTACGTACGTACGT\n")
        (genomes / "mm10.fa").write_text(
            ">chr1\nACGTACGTACGTACGTACGT\n", encoding="ascii"
        )

        (liftover / "hg19ToHg38.over.chain.gz").write_bytes(b"tiny human chain\n")
        (liftover / "mm9ToMm10.over.chain.gz").write_bytes(b"tiny mouse chain\n")
        lift_over = liftover / "liftOver"
        lift_over.write_text(
            "#!/usr/bin/env python3\n"
            "from pathlib import Path\n"
            "import sys\n"
            "source = Path(sys.argv[2])\n"
            "mapped = Path(sys.argv[4])\n"
            "unmapped = Path(sys.argv[5])\n"
            "mapped.write_text(source.read_text())\n"
            "unmapped.write_text('')\n",
            encoding="utf-8",
        )
        lift_over.chmod(lift_over.stat().st_mode | stat.S_IXUSR)

        for species, prefix in (("human", "h"), ("mouse", "m")):
            fantom = self.raw / "fantom5" / species
            fantom.mkdir(parents=True, exist_ok=True)
            peak = f"chr1_{prefix}peak1"
            (fantom / "fixture_annotation.txt").write_text(
                "00Annotation\tshort_description\tdescription\tassociation_with_transcript\tentrezgene_id\thgnc_id\tuniprot_id\n"
                f"{peak}\tpromoter@{prefix.upper()}GENE1\tfixture\tgene\tEntrez:1\tHGNC:1\tUniProt:P1\n",
                encoding="utf-8",
            )
            (fantom / "fixture_coord.bed").write_text(
                f"chr1\t0\t20\t{peak}\t0\t+\t5\t6\n",
                encoding="utf-8",
            )
            (fantom / "fixture_tpm.txt").write_text(
                f"00Annotation\tHeart replicate1\tHeart replicate2\n{peak}\t2.0\tNA\n",
                encoding="utf-8",
            )

        tool = crispritz / "tool" / "sourceCode" / "Python_Scripts" / "Scores"
        tool.mkdir(parents=True, exist_ok=True)
        transient = (
            crispritz
            / "tool"
            / "sourceCode"
            / "Python_Scripts"
            / "Scores"
            / "__pycache__"
        )
        transient.mkdir(parents=True, exist_ok=True)
        (transient / "fixture.cpython-313.pyc").write_bytes(b"generated cache")
        binary = crispritz / "tool" / "sourceCode" / "searchBruteForce"
        binary.write_bytes(b"fake crispritz binary")
        (tool / "mismatch_score.pkl").write_bytes(b"mismatch")
        (tool / "PAM_scores.pkl").write_bytes(b"pam scores")
        (crispritz / "pam").mkdir(parents=True, exist_ok=True)
        (crispritz / "pam" / "ngg.txt").write_text("NGG\n", encoding="ascii")
        for assembly in ("hg38", "mm10"):
            genome_dir = crispritz / "genomes" / assembly
            genome_dir.mkdir(parents=True, exist_ok=True)
            (genome_dir / "chr1.fa").write_text(">chr1\nACGT\n", encoding="ascii")

    def _build(self, *extra: str) -> Path:
        args = build_parser().parse_args(
            [
                "--raw-dir",
                str(self.raw),
                "--output-dir",
                str(self.output),
                "--schema",
                str(
                    Path(__file__).parents[1]
                    / "reference-data/manifests/resource-manifest.schema.json"
                ),
                *extra,
            ]
        )
        return build(args)

    def test_builds_and_verifies_complete_fixture(self) -> None:
        output = self._build("--release-id", "fixture-2026.09")

        manifest_path = output / "manifests" / "resources.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        report = verify_manifest(manifest, output, deep=True, require_complete=True)
        self.assertTrue(report["valid"], report["issues"])
        self.assertEqual("fixture-2026.09", manifest["release_id"])
        self.assertTrue(
            (output / "annotations/human/gencode/v48/annotation.gtf.gz").is_file()
        )
        self.assertTrue((output / "genomes/human/hg38/genome.fa.fai").is_file())
        self.assertFalse(list(output.glob("*.staging-*")))
        self.assertFalse(
            list((output / "offtarget/crispritz/2.6.6/tool").rglob("__pycache__"))
        )

        with gzip.open(
            output / "annotations/human/gencode/v48/annotation.gtf.gz",
            "rt",
            encoding="utf-8",
        ) as handle:
            self.assertIn("GENE1", handle.read())

        fantom_db = output / "expression/fantom5/fantom5.sqlite3"
        self.assertGreater(fantom_db.stat().st_size, 0)

    def test_existing_output_requires_replace(self) -> None:
        self.output.mkdir()
        with self.assertRaises(FileExistsError):
            self._build()

    def test_replace_swaps_completed_tree(self) -> None:
        self._build()
        marker = self.output / "stale-marker"
        marker.write_text("old", encoding="utf-8")
        self._build("--replace")
        self.assertFalse(marker.exists())
        self.assertFalse(list(self.root.glob(".reference-data.previous-*")))

    def test_missing_fantom_fails_before_staging(self) -> None:
        shutil.rmtree(self.raw / "fantom5" / "human")
        with self.assertRaises(FileNotFoundError):
            self._build()
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob(".reference-data.staging-*")))

    def test_raw_directory_cannot_be_replaced(self) -> None:
        args = build_parser().parse_args(
            [
                "--raw-dir",
                str(self.raw),
                "--output-dir",
                str(self.raw),
                "--schema",
                str(
                    Path(__file__).parents[1]
                    / "reference-data/manifests/resource-manifest.schema.json"
                ),
            ]
        )
        with self.assertRaises(ValueError):
            build(args)

    def test_macos_crispritz_binary_gets_cross_platform_launcher(self) -> None:
        destination = self.root / "launcher-output"
        binary = destination / "tool" / "sourceCode" / "searchBruteForce"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"\xcf\xfa\xed\xfe" + b"darwin fixture")
        linux_binary = destination / "tool" / "searchBruteForce.linux"
        linux_binary.write_bytes(b"linux fixture")
        linux_binary.chmod(0o755)

        ensure_crispritz_launcher(destination, binary)

        self.assertEqual(CRISPRITZ_LAUNCHER, binary.read_text(encoding="ascii"))
        self.assertEqual(
            b"\xcf\xfa\xed\xfe",
            (binary.parent / "searchBruteForce.darwin.x86_64").read_bytes()[:4],
        )


if __name__ == "__main__":
    unittest.main()
