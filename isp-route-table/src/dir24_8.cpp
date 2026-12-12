#include "rte/dir24_8.hpp"

#include <algorithm>
#include <stdexcept>

namespace rte {

Dir24_8::Dir24_8() : tbl24_(std::size_t{1} << 24, encode(kNoRoute, 0)) {}

std::uint32_t Dir24_8::allocate_group(std::uint32_t fill) {
    std::uint32_t group = 0;
    if (!free_groups_.empty()) {
        group = free_groups_.back();
        free_groups_.pop_back();
    } else {
        group = static_cast<std::uint32_t>(tbl8_.size() / 256);
        tbl8_.resize(tbl8_.size() + 256);
    }
    const auto base = static_cast<std::size_t>(group) << 8;
    std::fill_n(tbl8_.begin() + static_cast<std::ptrdiff_t>(base), 256, fill);
    last_writes_ += 256;
    return group;
}

void Dir24_8::maybe_collapse(std::size_t slot) {
    const auto entry = tbl24_[slot];
    if ((entry & kGroupFlag) == 0) {
        return;
    }
    const auto group = entry & kValueMask;
    const auto base = static_cast<std::size_t>(group) << 8;
    const auto first = tbl8_[base];
    if (depth_of(first) > 24) {
        return;
    }
    for (std::size_t j = 1; j < 256; ++j) {
        if (tbl8_[base + j] != first) {
            return;
        }
    }
    tbl24_[slot] = first;
    free_groups_.push_back(group);
    ++last_writes_;
}

bool Dir24_8::insert(const Prefix& prefix, NextHopIndex next_hop) {
    last_writes_ = 0;
    const auto value = encode(next_hop, prefix.length);
    if (prefix.length <= 24) {
        const std::size_t first = prefix.network >> 8;
        const std::size_t count = std::size_t{1} << (24 - prefix.length);
        for (std::size_t slot = first; slot < first + count; ++slot) {
            const auto entry = tbl24_[slot];
            if ((entry & kGroupFlag) != 0) {
                const auto base = static_cast<std::size_t>(entry & kValueMask) << 8;
                for (std::size_t j = 0; j < 256; ++j) {
                    if (depth_of(tbl8_[base + j]) <= prefix.length) {
                        tbl8_[base + j] = value;
                        ++last_writes_;
                    }
                }
            } else if (depth_of(entry) <= prefix.length) {
                tbl24_[slot] = value;
                ++last_writes_;
            }
        }
        return true;
    }
    const std::size_t slot = prefix.network >> 8;
    if ((tbl24_[slot] & kGroupFlag) == 0) {
        if (free_groups_.empty() && tbl8_.size() / 256 >= kMaxGroups) {
            return false;
        }
        const auto group = allocate_group(tbl24_[slot]);
        tbl24_[slot] = kGroupFlag | group;
    }
    const auto base = static_cast<std::size_t>(tbl24_[slot] & kValueMask) << 8;
    const std::size_t start = prefix.network & 0xFFU;
    const std::size_t count = std::size_t{1} << (32 - prefix.length);
    for (std::size_t j = start; j < start + count; ++j) {
        if (depth_of(tbl8_[base + j]) <= prefix.length) {
            tbl8_[base + j] = value;
            ++last_writes_;
        }
    }
    return true;
}

void Dir24_8::erase(const Prefix& prefix, const BinaryTrie& reference) {
    last_writes_ = 0;
    std::uint32_t replacement = encode(kNoRoute, 0);
    if (prefix.length > 0) {
        if (const auto parent = reference.longest_match(prefix.network, prefix.length - 1)) {
            replacement = encode(parent->next_hop, parent->length);
        }
    }
    const auto hand_back = [&](std::uint32_t& entry) {
        if (depth_of(entry) == prefix.length) {
            entry = replacement;
            ++last_writes_;
        }
    };
    if (prefix.length <= 24) {
        const std::size_t first = prefix.network >> 8;
        const std::size_t count = std::size_t{1} << (24 - prefix.length);
        for (std::size_t slot = first; slot < first + count; ++slot) {
            const auto entry = tbl24_[slot];
            if ((entry & kGroupFlag) != 0) {
                const auto base = static_cast<std::size_t>(entry & kValueMask) << 8;
                for (std::size_t j = 0; j < 256; ++j) {
                    hand_back(tbl8_[base + j]);
                }
                maybe_collapse(slot);
            } else {
                hand_back(tbl24_[slot]);
            }
        }
        return;
    }
    const std::size_t slot = prefix.network >> 8;
    if ((tbl24_[slot] & kGroupFlag) == 0) {
        return;
    }
    const auto base = static_cast<std::size_t>(tbl24_[slot] & kValueMask) << 8;
    const std::size_t start = prefix.network & 0xFFU;
    const std::size_t count = std::size_t{1} << (32 - prefix.length);
    for (std::size_t j = start; j < start + count; ++j) {
        hand_back(tbl8_[base + j]);
    }
    maybe_collapse(slot);
}

Dir24_8 Dir24_8::build(const BinaryTrie& trie) {
    std::vector<std::pair<Prefix, NextHopIndex>> routes;
    routes.reserve(trie.size());
    trie.for_each([&](const Prefix& p, NextHopIndex nh) { routes.emplace_back(p, nh); });
    std::stable_sort(routes.begin(), routes.end(),
                     [](const auto& a, const auto& b) { return a.first.length < b.first.length; });
    Dir24_8 table;
    for (const auto& [prefix, nh] : routes) {
        if (!table.insert(prefix, nh)) {
            throw std::length_error("DIR-24-8: out of second-level groups");
        }
    }
    return table;
}

std::size_t Dir24_8::memory_bytes() const noexcept {
    return (tbl24_.capacity() + tbl8_.capacity() + free_groups_.capacity()) * sizeof(std::uint32_t);
}

bool operator==(const Dir24_8& a, const Dir24_8& b) noexcept {
    // Group numbers may differ between two tables that hold the same routes,
    // so compare what each slot resolves to rather than the raw words.
    for (std::size_t slot = 0; slot < a.tbl24_.size(); ++slot) {
        const auto ea = a.tbl24_[slot];
        const auto eb = b.tbl24_[slot];
        const bool ga = (ea & Dir24_8::kGroupFlag) != 0;
        const bool gb = (eb & Dir24_8::kGroupFlag) != 0;
        if (ga != gb) {
            return false;
        }
        if (!ga) {
            if (ea != eb) {
                return false;
            }
            continue;
        }
        const auto base_a = static_cast<std::size_t>(ea & Dir24_8::kValueMask) << 8;
        const auto base_b = static_cast<std::size_t>(eb & Dir24_8::kValueMask) << 8;
        if (!std::equal(a.tbl8_.begin() + static_cast<std::ptrdiff_t>(base_a),
                        a.tbl8_.begin() + static_cast<std::ptrdiff_t>(base_a + 256),
                        b.tbl8_.begin() + static_cast<std::ptrdiff_t>(base_b))) {
            return false;
        }
    }
    return true;
}

}  // namespace rte
