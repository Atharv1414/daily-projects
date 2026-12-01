#pragma once

#include <cstddef>
#include <list>
#include <optional>
#include <unordered_map>

#include "pcc/types.hpp"

namespace pcc {

/// Recency-ordered set of keys with O(1) touch, insert, remove and pop. Front is the most
/// recently used key, back the least recently used. The building block of every policy.
class LruList {
  public:
    [[nodiscard]] bool contains(Key key) const { return index_.contains(key); }
    [[nodiscard]] std::size_t size() const noexcept { return index_.size(); }
    [[nodiscard]] bool empty() const noexcept { return index_.empty(); }

    /// Inserts at the front. Returns false (and changes nothing) if the key is present.
    bool push_front(Key key);
    /// Moves an existing key to the front. Returns false if absent.
    bool touch(Key key);
    /// Removes a key wherever it is. Returns false if absent.
    bool erase(Key key);
    /// Removes and returns the least recently used key.
    std::optional<Key> pop_back();
    [[nodiscard]] std::optional<Key> back() const;
    [[nodiscard]] std::optional<Key> front() const;

  private:
    std::list<Key> order_;
    std::unordered_map<Key, std::list<Key>::iterator> index_;
};

}  // namespace pcc
