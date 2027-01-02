#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace disclosure {

struct Link {
    std::uint32_t a = 0;
    std::uint32_t b = 0;
    double similarity = 0.0;
};

/// A set of similar texts. Each member was compared directly with the lead.
struct Group {
    struct Member {
        std::uint32_t item = 0;
        double similarity = 0.0;
    };
    std::uint32_t lead = 0;
    std::vector<Member> members;
};

/// Picks the item with the most unplaced neighbours as a lead, puts those neighbours in its
/// group, and repeats. Every member is therefore at least as similar to its lead as the links
/// allow, which is what makes "read the lead, then only the changes" safe.
[[nodiscard]] std::vector<Group> group_around_leads(std::size_t count, std::span<const Link> links);

/// Joins everything connected by any chain of links (union-find). Kept for comparison: the two
/// ends of a chain can have little in common. Returns a group number for each item.
[[nodiscard]] std::vector<std::uint32_t> group_by_chains(std::size_t count,
                                                         std::span<const Link> links);

}  // namespace disclosure
