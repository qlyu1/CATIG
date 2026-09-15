// Vivo-sgRNA candidate index. Only filters comparisons; CRISPRitz verifies hits.
#pragma once
#include <algorithm>
#include <bitset>
#include <cstdint>
#include <numeric>
#include <unordered_map>
#include <vector>

namespace vivo {
class SeedIndex {
    struct Block {
        int begin, end;
        std::unordered_map<std::uint64_t, std::vector<int>> buckets;
    };
    std::vector<Block> blocks;
    std::vector<int> all, ambiguous;
    int length;
    bool enabled;

    std::uint64_t block_key(std::uint64_t key, const Block& block) const {
        const int bits = 2 * (block.end - block.begin);
        const auto mask = bits == 64 ? ~std::uint64_t(0) : (std::uint64_t(1) << bits) - 1;
        return (key >> (2 * (length - block.end))) & mask;
    }

    static bool encode(const std::vector<std::bitset<4>>& bases, int start,
                       int end, std::uint64_t& key) {
        key = 0;
        for (int j = start; j < end; ++j) {
            const auto base = bases[j].to_ulong();
            // N (zero in a genome) and IUPAC masks retain the upstream path.
            if (base == 0 || (base & (base - 1)) != 0) return false;
            const unsigned code = base == 1 ? 0 : base == 2 ? 1 : base == 4 ? 2 : 3;
            key = (key << 2) | code;
        }
        return true;
    }

public:
    SeedIndex(const std::vector<std::vector<std::bitset<4>>>& guides,
              int guide_length, int mismatches)
        : length(guide_length), enabled(guides.size() >= 32 && guide_length <= 32
                                       && mismatches >= 0 && mismatches < guide_length) {
        all.resize(guides.size());
        std::iota(all.begin(), all.end(), 0);
        if (!enabled) return;
        // Pigeonhole principle: <= k mismatches implies one of k+1 disjoint
        // blocks matches exactly. Every returned ID still gets full verification.
        const int count = mismatches + 1;
        for (int b = 0; b < count; ++b)
            blocks.push_back({b * length / count, (b + 1) * length / count, {}});
        for (int id : all) {
            std::uint64_t key;
            if (!encode(guides[id], 0, length, key)) {
                ambiguous.push_back(id);
                continue;
            }
            for (auto& block : blocks) {
                block.buckets[block_key(key, block)].push_back(id);
            }
        }
    }

    // Buffers belong to one OpenMP thread. Index data is immutable during search.
    const std::vector<int>& query(const std::vector<std::bitset<4>>& genome,
                                 int start, std::vector<int>& hits,
                                 std::vector<std::uint32_t>& seen,
                                 std::uint32_t& generation) const {
        if (!enabled) return all;
        std::uint64_t key;
        if (!encode(genome, start, start + length, key)) return all;
        hits.clear();
        if (++generation == 0) {
            std::fill(seen.begin(), seen.end(), 0);
            generation = 1;
        }
        for (int id : ambiguous) {
            hits.push_back(id);
            seen[id] = generation;
        }
        for (const auto& block : blocks) {
            const auto found = block.buckets.find(block_key(key, block));
            if (found == block.buckets.end()) continue;
            for (int id : found->second) {
                if (seen[id] == generation) continue;
                seen[id] = generation;
                hits.push_back(id);
            }
        }
        return hits;
    }
};
} // namespace vivo
