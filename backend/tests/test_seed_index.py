"""Independent filter oracle and source-keyed build checks (no reference genome)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.design.native import build


def test_native_filter_never_drops_a_valid_hit(tmp_path):
    try:
        cxx = build.compiler()
    except RuntimeError as error:
        pytest.skip(str(error))
    source = tmp_path / "oracle.cpp"
    source.write_text(
        r"""
#include "seed_index.hpp"
#include <cassert>
#include <random>
#include <limits>
using Bases = std::vector<std::bitset<4>>;
int main() {
    std::mt19937 rng(20260915);
    std::vector<Bases> guides(256, Bases(20));
    for (auto& guide : guides)
        for (auto& base : guide) base = 1u << (rng() % 4);
    guides[254][0] = 15; // ambiguous candidate must always be considered
    guides[255] = guides[0]; // duplicate sequences remain separate guide IDs
    for (int k = 0; k <= 6; ++k) {
        vivo::SeedIndex index(guides, 20, k);
        std::vector<int> hits;
        std::vector<std::uint32_t> seen(guides.size(), 1);
        std::uint32_t generation = std::numeric_limits<std::uint32_t>::max();
        for (int trial = 0; trial < 3000; ++trial) {
            Bases target = guides[rng() % guides.size()];
            for (int n = 0; n < trial % 9; ++n) target[rng() % 20] = 1u << (rng() % 4);
            if (trial % 7 == 0) target[rng() % 20] = rng() % 16; // N/IUPAC masks
            auto candidates = index.query(target, 0, hits, seen, generation);
            std::vector<bool> admitted(guides.size(), false);
            for (int id : candidates) {
                assert(!admitted[id]);
                admitted[id] = true;
            }
            for (int id = 0; id < int(guides.size()); ++id) {
                int mismatch = 0;
                for (int j = 0; j < 20; ++j) {
                    if ((target[j] & guides[id][j]) == 0) {
                        ++mismatch;
                        if (target[j] == 0) mismatch += 100;
                    }
                }
                if (mismatch <= k) assert(admitted[id]);
            }
        }
    }
}
""",
        encoding="ascii",
    )
    binary = tmp_path / "oracle"
    subprocess.run(
        [cxx, "-std=c++11", "-O2", "-I", str(build.HEADER.parent), str(source), "-o", str(binary)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    subprocess.run([str(binary)], check=True, timeout=30)


def test_cached_binary_must_match_all_sources(tmp_path, monkeypatch):
    source = tmp_path / "source"
    for name in build.SOURCES:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("source-version-1")
    cache = tmp_path / "cache"
    monkeypatch.setattr(build, "PACKAGED_CACHE", tmp_path / "packaged")
    with pytest.raises(RuntimeError, match="accelerator is missing"):
        build.prepare_binary(source, cache)
    binary = cache / build.build_key(source) / "search"
    binary.parent.mkdir(parents=True)
    binary.write_text("test binary")
    binary.chmod(0o755)
    assert build.prepare_binary(source, cache) == binary
    monkeypatch.chdir(tmp_path)
    assert build.prepare_binary(Path("source"), Path("cache")) == binary
    (source / "main.cpp").write_text("source-version-2")
    with pytest.raises(RuntimeError, match="accelerator is missing"):
        build.prepare_binary(source, cache)
    # A different source version never overwrites the old executable.
    assert binary.read_text() == "test binary"
