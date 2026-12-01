#pragma once

#include <cstdint>
#include <optional>

namespace pcc {

/// Keys inside the eviction machinery are 64-bit hashes of the user's string key.
using Key = std::uint64_t;

/// What a policy decided when asked to make room for a new key.
struct InsertOutcome {
    /// False when an admission filter refused the new key outright.
    bool admitted{true};
    /// A resident key that must now be dropped from storage, if any.
    std::optional<Key> evicted{};
};

}  // namespace pcc
