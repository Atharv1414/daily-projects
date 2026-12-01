#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <future>
#include <memory>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "pcc/clock.hpp"
#include "pcc/policy.hpp"
#include "pcc/timer_wheel.hpp"

namespace pcc {

struct CacheConfig {
    std::size_t capacity{10'000};  ///< total entries across all shards
    std::size_t shards{16};        ///< rounded up to a power of two
    PolicyKind policy{PolicyKind::WTinyLfu};
    std::size_t max_key_bytes{250};
    std::size_t max_value_bytes{64 * 1024};
    std::uint64_t default_ttl_ms{0};  ///< 0 = no expiry unless the caller gives one
    std::uint64_t timer_tick_ms{10};
};

/// Thrown for configuration mistakes and invalid keys.
class CacheError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

struct CacheStats {
    std::uint64_t hits{0};
    std::uint64_t misses{0};
    std::uint64_t stores{0};
    std::uint64_t evictions{0};
    std::uint64_t expirations{0};
    std::uint64_t deletes{0};
    std::uint64_t oversize_rejections{0};
    std::uint64_t loads{0};            ///< loader calls made by get_or_load
    std::uint64_t coalesced_loads{0};  ///< callers that waited on someone else's load
    std::uint64_t load_failures{0};
    std::size_t entries{0};

    [[nodiscard]] double hit_ratio() const noexcept {
        const auto total = hits + misses;
        return total == 0 ? 0.0 : static_cast<double>(hits) / static_cast<double>(total);
    }
};

enum class PutStatus { Stored, Evicted, TooLarge };

/// A thread-safe, size-bounded, TTL-aware cache for product records.
///
/// Keys are hashed to one of N shards; each shard has its own mutex, hash map, eviction policy
/// and timer wheel, so threads touching different shards never contend. `get_or_load` adds
/// single-flight loading: when many requests miss on the same product at once (a cold start or
/// an expiry on a best-seller), exactly one of them calls the catalogue database and the rest
/// wait for its result.
class ShardedCache {
  public:
    using Loader = std::function<std::string(std::string_view key)>;

    explicit ShardedCache(CacheConfig config,
                          std::shared_ptr<const Clock> clock = std::make_shared<SteadyClock>());

    [[nodiscard]] std::optional<std::string> get(std::string_view key);
    /// `ttl_ms` of nullopt uses the configured default; 0 means never expire.
    PutStatus put(std::string_view key, std::string value,
                  std::optional<std::uint64_t> ttl_ms = std::nullopt);
    bool erase(std::string_view key);
    /// Remaining time to live; nullopt if absent, 0 if the key never expires.
    [[nodiscard]] std::optional<std::uint64_t> ttl_remaining(std::string_view key);

    /// Read-through with request coalescing. Loader exceptions propagate to every waiter and
    /// nothing is cached, so the next call retries.
    [[nodiscard]] std::string get_or_load(std::string_view key, const Loader& loader,
                                          std::optional<std::uint64_t> ttl_ms = std::nullopt);

    /// Proactively drops expired entries in every shard; returns how many.
    std::size_t expire_now();

    [[nodiscard]] std::size_t size() const;
    [[nodiscard]] CacheStats stats() const;
    [[nodiscard]] const CacheConfig& config() const noexcept { return config_; }
    [[nodiscard]] std::size_t shard_count() const noexcept { return shards_.size(); }

  private:
    struct Entry {
        std::string key;
        std::string value;
        std::uint64_t expires_at_ms;  // 0 = never
    };
    struct Shard {
        Shard(PolicyKind kind, std::size_t capacity, std::uint64_t tick_ms, std::uint64_t now)
            : policy(make_policy(kind, capacity)), wheel(tick_ms, now) {}
        mutable std::mutex mutex;
        std::unordered_map<Key, Entry> entries;
        std::unique_ptr<EvictionPolicy> policy;
        TimerWheel wheel;
    };
    struct Counters {
        std::atomic<std::uint64_t> hits{0}, misses{0}, stores{0}, evictions{0}, expirations{0},
            deletes{0}, oversize{0}, loads{0}, coalesced{0}, load_failures{0};
    };

    void validate_key(std::string_view key) const;
    [[nodiscard]] Shard& shard_for(Key hash) const;
    /// Requires the shard lock. Removes expired entries reported by the wheel.
    std::size_t expire_locked(Shard& shard, std::uint64_t now);
    void remove_locked(Shard& shard, Key hash);
    [[nodiscard]] std::optional<std::string> lookup(std::string_view key, bool record);

    CacheConfig config_;
    std::shared_ptr<const Clock> clock_;
    std::vector<std::unique_ptr<Shard>> shards_;
    std::size_t shard_mask_;
    mutable Counters counters_;

    std::mutex inflight_mutex_;
    std::unordered_map<std::string, std::shared_future<std::string>> inflight_;
};

}  // namespace pcc
