"""Build a source-keyed CRISPRitz accelerator without modifying reference data.

The two guide-enumeration loops are replaced; the original verifier, PAM scan,
coordinates, IUPAC handling and output writer are compiled unchanged.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

SOURCES = (
    "main.cpp",
    "profiling.cpp",
    "guide_searching.cpp",
    "pam_searching.cpp",
    "pre_computation.cpp",
    "reading.cpp",
    "analysis.cpp",
    "include/crispritz.h",
)
HEADER = Path(__file__).with_name("seed_index.hpp")
PACKAGED_CACHE = Path("/usr/local/lib/vivo-sgrna/native")


def patched_search(source: str) -> str:
    def substitute(old: str, new: str) -> None:
        nonlocal source
        if source.count(old) != 1:
            raise RuntimeError("Unsupported CRISPRitz source; accelerator patch was not applied")
        source = source.replace(old, new, 1)

    substitute('#include "include/crispritz.h"', '#include "include/crispritz.h"\n#include "seed_index.hpp"')
    # A reverse complement is only 23 bases. Starting an OpenMP team for every
    # hit is more expensive than doing these independent assignments serially.
    substitute("#pragma omp parallel for\n\tfor (int j = 0; j < guidelen; j++)", "for (int j = 0; j < guidelen; j++)")
    substitute(
        "int pampossize = pamindices.size();",
        "static const vivo::SeedIndex forward(guidesbit, guidelencorrected, inputmissmatch);\n"
        "\tstatic const vivo::SeedIndex reverse_index(reverseguidesbit, guidelencorrected, inputmissmatch);\n"
        "\tint pampossize = pamindices.size();",
    )
    # Upstream has this pragma twice; target the first region by its following loop.
    marker = (
        "// #pragma omp for simd schedule(static) nowait\n#pragma omp for\n\t\tfor (int i = 0; i < pampossize; i++)"
    )
    substitute(
        marker,
        "std::vector<int> seed_hits;\n\t\tstd::vector<std::uint32_t> seed_seen(totalguides, 0);\n"
        "\t\tstd::uint32_t seed_generation = 0;\n#pragma omp for\n"
        "\t\tfor (int i = 0; i < pampossize; i++)",
    )
    loop = "for (int guidecount = 0; guidecount < totalguides; guidecount++)"
    if source.count(loop) != 2:
        raise RuntimeError("Unsupported CRISPRitz guide loops")
    source = source.replace(
        loop, "for (int guidecount : forward.query(genomebit, pamindices[i], seed_hits, seed_seen, seed_generation))", 1
    )
    source = source.replace(
        loop,
        "for (int guidecount : reverse_index.query(genomebit, pamlimit + pamindicesreverse[i], "
        "seed_hits, seed_seen, seed_generation))",
        1,
    )
    return source


def patched_main(source: str) -> str:
    for call in ("profilersetting();", "profiler();"):
        if source.count(call) != 1:
            raise RuntimeError("Unsupported CRISPRitz profiling calls")
        source = source.replace(call, f"if (noprofile == 'p') {call}")
    return source


def build_key(source_dir: Path) -> str:
    digest = hashlib.sha256()
    for name in SOURCES:
        digest.update(name.encode())
        digest.update((source_dir / name).read_bytes())
    digest.update(HEADER.read_bytes())
    digest.update(Path(__file__).read_bytes())
    digest.update(f"{platform.system()}-{platform.machine()}-O3-openmp".encode())
    return digest.hexdigest()[:24]


def compiler() -> str:
    candidates = [os.environ.get("CXX", "")]
    if platform.system() == "Darwin":
        candidates.extend(f"g++-{version}" for version in range(16, 11, -1))
    else:
        candidates.append("g++")
    for candidate in candidates:
        if candidate and (found := shutil.which(candidate)):
            return found
    raise RuntimeError("CRISPRitz acceleration requires GCC with OpenMP: macOS `brew install gcc`; Linux `g++`.")


def prepare_binary(source_dir: Path, cache_root: Path, *, compile_missing: bool = False) -> Path:
    source_dir = source_dir.resolve()
    cache_root = cache_root.resolve()
    key = build_key(source_dir)
    for root in (PACKAGED_CACHE, cache_root):
        binary = root / key / "search"
        if binary.is_file() and os.access(binary, os.X_OK):
            return binary
    if not compile_missing:
        raise RuntimeError("CRISPRitz accelerator is missing; run ./scripts/dev.sh worker or rebuild the backend image")
    destination = cache_root / key
    destination.mkdir(parents=True, exist_ok=True)
    binary = destination / "search"
    # Concurrent workers share one build; never overwrite a running executable.
    with (destination / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if binary.is_file() and os.access(binary, os.X_OK):
            return binary
        with tempfile.TemporaryDirectory(prefix="build-", dir=destination) as temporary:
            work = Path(temporary)
            for name in SOURCES:
                target = work / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source_dir / name, target)
            search = work / "guide_searching.cpp"
            search.write_text(patched_search(search.read_text()), encoding="utf-8")
            entry = work / "main.cpp"
            entry.write_text(patched_main(entry.read_text()), encoding="utf-8")
            shutil.copyfile(HEADER, work / HEADER.name)
            result = subprocess.run(
                [
                    compiler(),
                    "-std=c++11",
                    "-O3",
                    "-fopenmp",
                    *(str(work / n) for n in SOURCES if n.endswith(".cpp")),
                    "-o",
                    str(work / "search"),
                ],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            if result.returncode:
                raise RuntimeError(f"CRISPRitz accelerator build failed:\n{result.stderr[-4000:]}")
            (work / "search").replace(binary)
    return binary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    print(prepare_binary(args.source, args.cache, compile_missing=True))


if __name__ == "__main__":
    main()
