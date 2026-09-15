"""Native differential tests: complete hit multisets, scores, and scaling.

Requires the small bundled CRISPRitz C++ sources and an OpenMP compiler. No
genome download or full reference scan; generated fixtures are deterministic.
"""

from __future__ import annotations

import csv
import os
import random
import subprocess
import time
from collections import Counter
from pathlib import Path

import pytest

from app.design.native.build import SOURCES, compiler, patched_search, prepare_binary
from app.design.offtarget import CrispritzResources, score_crispritz_targets

REFERENCE = Path(__file__).resolve().parents[2] / "reference-data/offtarget/crispritz/2.6.6"


@pytest.fixture(scope="module")
def native_binaries(tmp_path_factory):
    source = REFERENCE / "tool/sourceCode/CRISPRofiler"
    if not all((source / name).is_file() for name in SOURCES):
        pytest.skip("CRISPRitz native differential test requires bundled C++ sources")
    try:
        cxx = compiler()
    except RuntimeError as error:
        pytest.skip(str(error))
    work = tmp_path_factory.mktemp("crispritz-native")
    baseline = work / "baseline"
    subprocess.run(
        [
            cxx,
            "-std=c++11",
            "-O3",
            "-fopenmp",
            *(str(source / n) for n in SOURCES if n.endswith(".cpp")),
            "-o",
            str(baseline),
        ],
        check=True,
        capture_output=True,
        timeout=180,
    )
    accelerated = prepare_binary(source, work / "cache", compile_missing=True)
    return baseline, accelerated


def execute(binary, root, genome, guides, mismatches, *, mode="r", threads=1, variant=1, pam=3):
    root.mkdir(parents=True)
    reference = root / "genome"
    reference.mkdir()
    # Two contigs check index reuse and preservation of distinct loci.
    for name, sequence in genome.items():
        (reference / f"{name}.fa").write_text(f">{name}\n{sequence}\n", encoding="ascii")
    guide_file = root / "guides.txt"
    guide_file.write_text("".join(f"{g}NNN\n" if pam > 0 else f"NNN{g}\n" for g in guides))
    pam_file = root / "pam.txt"
    pam_file.write_text("N" * 20 + "NGG 3\n" if pam > 0 else "TTT" + "N" * 20 + " -3\n")
    started = time.perf_counter()
    subprocess.run(
        [
            str(binary),
            f"{reference}/",
            str(pam_file),
            str(guide_file),
            str(mismatches),
            "hits",
            str(threads),
            mode,
            str(variant),
        ],
        cwd=root,
        check=True,
        capture_output=True,
        timeout=120,
        env={**os.environ, "OMP_NUM_THREADS": str(threads)},
    )
    elapsed = time.perf_counter() - started
    target = root / "hits.targets.txt"
    with target.open() as handle:
        rows = Counter(tuple(sorted(row.items())) for row in csv.DictReader(handle, delimiter="\t"))
    return target, rows, elapsed


def fixture_sequences(count=180):
    rng = random.Random(20260915)
    guides = ["".join(rng.choices("ACGT", k=20)) for _ in range(count)]
    rc = str.maketrans("ACGTRYMKSWBDHVN", "TGCAYRKMSWVHDBN")
    pieces = ["".join(rng.choices("ACGT", k=20000))]
    for guide in guides[:40]:
        upstream_pam_site = "TTT" + guide
        pieces.extend(["N" * 24, upstream_pam_site, "N" * 24, upstream_pam_site.translate(rc)[::-1]])
        for mismatches in range(8):
            bases = list(guide)
            for position in rng.sample(range(20), mismatches):
                bases[position] = rng.choice([b for b in "ACGT" if b != bases[position]])
            site = "".join(bases) + "AGG"
            pieces.extend(["N" * 24, site, "N" * 24, site.translate(rc)[::-1]])
        for symbol in "NRYSWKMBDHV":
            site = guide[:9] + symbol + guide[10:] + "RGG"
            pieces.extend(["N" * 24, site, "N" * 24, site.translate(rc)[::-1]])
    # Ambiguous query masks also exercise exhaustive fallback.
    if count >= 3:
        guides[-3:] = ["R" + guides[-3][1:], "N" + guides[-2][1:], "SW" + guides[-1][2:]]
    if count >= 4:
        guides[-4] = guides[0]
    return guides, {"chrFixture": "".join(pieces).lower(), "chrFixture_alt": "N" * 30 + guides[0] + "TGG" + "N" * 30}


@pytest.mark.parametrize("mismatches", range(7))
def test_all_hits_and_cfd_match_upstream(native_binaries, tmp_path, mismatches):
    guides, genome = fixture_sequences()
    baseline, accelerated = native_binaries
    original, expected, _ = execute(baseline, tmp_path / "original", genome, guides, mismatches, mode="t")
    result, actual, _ = execute(accelerated, tmp_path / "accelerated", genome, guides, mismatches, threads=2)
    assert actual == expected
    assert sum(actual.values()) > 0
    # Existing CFD model accepts canonical 20nt candidates, as the application does.
    canonical = tuple(g for g in guides if set(g) <= set("ACGT"))

    def canonical_rows(path):
        filtered = path.with_suffix(".canonical.txt")
        with path.open() as handle, filtered.open("w") as output:
            reader = csv.DictReader(handle, delimiter="\t")
            writer = csv.DictWriter(output, fieldnames=reader.fieldnames, delimiter="\t")
            writer.writeheader()
            writer.writerows(row for row in reader if row["crRNA"][:20] in canonical)
        return filtered

    resources = CrispritzResources(
        baseline,
        tmp_path,
        tmp_path,
        REFERENCE / "tool/sourceCode/Python_Scripts/Scores/mismatch_score.pkl",
        REFERENCE / "tool/sourceCode/Python_Scripts/Scores/PAM_scores.pkl",
    )
    assert score_crispritz_targets(
        canonical_rows(original), resources, canonical, mismatches=mismatches
    ) == score_crispritz_targets(canonical_rows(result), resources, canonical, mismatches=mismatches)


@pytest.mark.parametrize("count", [1, 31, 32])
@pytest.mark.parametrize("pam", [3, -3])
def test_small_batches_and_pam_orientation(native_binaries, tmp_path, count, pam):
    guides, genome = fixture_sequences(count)
    baseline, accelerated = native_binaries
    _, expected, _ = execute(baseline, tmp_path / "original", genome, guides, 3, pam=pam, variant=0)
    _, actual, _ = execute(accelerated, tmp_path / "accelerated", genome, guides, 3, pam=pam, variant=0, threads=2)
    assert actual == expected
    assert sum(actual.values()) > 0


def test_patch_rejects_unexpected_upstream():
    with pytest.raises(RuntimeError, match="Unsupported CRISPRitz"):
        patched_search("void guide_searching() {}")


@pytest.mark.parametrize("mismatches", [0, 3, 6])
def test_shipped_executable_matches_source_build(native_binaries, tmp_path, mismatches):
    shipped = REFERENCE / "tool/sourceCode/searchBruteForce"
    if not shipped.is_file():
        pytest.skip("Original platform executable is not bundled")
    guides, genome = fixture_sequences()
    _, accelerated = native_binaries
    _, expected, _ = execute(shipped, tmp_path / "shipped", genome, guides, mismatches, mode="t")
    _, actual, _ = execute(accelerated, tmp_path / "accelerated", genome, guides, mismatches)
    assert actual == expected


@pytest.mark.parametrize("count", [180, 3000, 30000])
def test_batch_scaling_preserves_all_hits(native_binaries, tmp_path, count):
    rng = random.Random(42)
    guides = ["".join(rng.choices("ACGT", k=20)) for _ in range(count)]
    genome = {"chrScale": "".join(rng.choices("ACGT", k=100000)) + "N" * 30 + guides[0] + "AGG" + "N" * 30}
    baseline, accelerated = native_binaries
    _, expected, old_time = execute(baseline, tmp_path / "original", genome, guides, 3, mode="t")
    _, actual, new_time = execute(accelerated, tmp_path / "accelerated", genome, guides, 3)
    assert actual == expected
    assert sum(actual.values()) > 0
    print(
        f"\n{count} guides, 100 kb, 1 thread: upstream={old_time:.3f}s seed={new_time:.3f}s "
        f"speedup={old_time / new_time:.2f}x; hits={sum(actual.values())}"
    )
