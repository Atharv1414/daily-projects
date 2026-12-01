#include "pcc/sharded_cache.hpp"

#include <bit>

#include "pcc/hash.hpp"

namespace pcc {
namespace {

constexpr auto kRelaxed = std::memory_order_relaxed;

void bump(std::atomic<std::uint64_t>& counter, std::uint64_t by = 1) {
    counter.fetch_add(by, kRelaxed);
}

}  // namespace

ShardedCache::ShardedCache(CacheConfig config, std::shared_ptr<const Clock> clock)
    : config_(config), clock_(std::move(clock)), shard_mask_(0) {
    if (!clock_) {
        throw CacheError("a clock is required");
    }
    if (config_.capacity == 0) {
        throw CacheError("capacity must be at least 1");
    }
    if (config_.shards == 0 || config_.shards > 1024) {
        throw CacheError("shards must be between 1 and 1024");
    }
    std::size_t shard_count = std::bit_ceil(config_.shards);
    while (shard_count > 1 && config_.capacity / shard_count < 2) {
        shard_count /= 2;  // never give a shard less than two entries
    }
    config_.shards = shard_count;
    shard_mask_ = shard_count - 1;
    const std::size_t per_shard = (config_.capacity + shard_count - 1) / shard_count;
    const std::uint64_t now = clock_->now_ms();
    shards_.reserve(shard_count);
    for (std::size_t i = 0; i < shard_count; ++i) {
        shards_.push_back(
            std::make_unique<Shard>(config_.policy, per_shard, config_.timer_tick_ms, now));
    }
}

void ShardedCache::validate_key(std::string_view key) const {
    if (key.empty() || key.size() > config_.max_key_bytes) {
        throw CacheError("key must be 1 to " + std::to_string(config_.max_key_bytes) + " bytes");
    }
    for (const char c : key) {
        const auto byte = static_cast<unsigned char>(c);
        if (byte <= 0x20 || byte == 0x7f) {
            throw CacheError("key must not contain spaces or control characters");
        }
    }
}

ShardedCache::Shard& ShardedCache::shard_for(Key hash) const {
    // High bits pick the shard; the policy and map use the full hash.
    return *shards_[static_cast<std::size_t>(hash >> 32U) & shard_mask_];
}

void ShardedCache::remove_locked(Shard& shard, Key hash) {
    shard.entries.erase(hash);
    shard.policy->on_remove(hash);
    shard.wheel.cancel(hash);
}

std::size_t ShardedCache::expire_locked(Shard& shard, std::uint64_t now) {
    std::size_t removed = 0;
    for (const Key hash : shard.wheel.advance(now)) {
        const auto it = shard.entries.find(hash);
        if (it != shard.entries.end() && it->second.expires_at_ms != 0 &&
            it->second.expires_at_ms <= now) {
            shard.entries.erase(it);
            shard.policy->on_remove(hash);
            ++removed;
        }
    }
    if (removed > 0) {
        bump(counters_.expirations, removed);
    }
    return removed;
}

std::optional<std::string> ShardedCache::lookup(std::string_view key, bool record) {
    validate_key(key);
    const Key hash = hash_key(key);
    Shard& shard = shard_for(hash);
    const std::uint64_t now = clock_->now_ms();
    std::lock_guard lock(shard.mutex);
    expire_locked(shard, now);
    const auto it = shard.entries.find(hash);
    if (it != shard.entries.end() && it->second.key == key) {
        if (it->second.expires_at_ms != 0 && it->second.expires_at_ms <= now) {
            remove_locked(shard, hash);  // lazy expiry between wheel ticks
            bump(counters_.expirations);
        } else {
            if (record) {
                shard.policy->on_hit(hash);
                bump(counters_.hits);
            }
            return it->second.value;
        }
    }
    if (record) {
        shard.policy->on_miss(hash);
        bump(counters_.misses);
    }
    return std::nullopt;
}

std::optional<std::string> ShardedCache::get(std::string_view key) { return lookup(key, true); }

PutStatus ShardedCache::put(std::string_view key, std::string value,
                            std::optional<std::uint64_t> ttl_ms) {
    validate_key(key);
    if (value.size() > config_.max_value_bytes) {
        bump(counters_.oversize);
        return PutStatus::TooLarge;
    }
    const Key hash = hash_key(key);
    Shard& shard = shard_for(hash);
    const std::uint64_t now = clock_->now_ms();
    const std::uint64_t ttl = ttl_ms.value_or(config_.default_ttl_ms);
    const std::uint64_t expires_at = ttl == 0 ? 0 : now + ttl;

    std::lock_guard lock(shard.mutex);
    expire_locked(shard, now);
    PutStatus status = PutStatus::Stored;
    const auto it = shard.entries.find(hash);
    if (it != shard.entries.end()) {
        // Overwrite (a 64-bit hash collision between different keys also lands here and
        // replaces the older key, which is the safe outcome for a cache).
        it->second.key = std::string(key);
        it->second.value = std::move(value);
        it->second.expires_at_ms = expires_at;
        shard.policy->on_hit(hash);
    } else {
        const InsertOutcome outcome = shard.policy->on_insert(hash);
        if (outcome.evicted) {
            bump(counters_.evictions);
            if (*outcome.evicted == hash) {
                return PutStatus::Evicted;  // admission filter preferred the resident keys
            }
            shard.entries.erase(*outcome.evicted);
            shard.wheel.cancel(*outcome.evicted);
        }
        if (!outcome.admitted) {
            return PutStatus::Evicted;
        }
        shard.entries.emplace(hash, Entry{std::string(key), std::move(value), expires_at});
    }
    if (expires_at == 0) {
        shard.wheel.cancel(hash);
    } else {
        shard.wheel.schedule(hash, expires_at);
    }
    bump(counters_.stores);
    return status;
}

bool ShardedCache::erase(std::string_view key) {
    validate_key(key);
    const Key hash = hash_key(key);
    Shard& shard = shard_for(hash);
    std::lock_guard lock(shard.mutex);
    const auto it = shard.entries.find(hash);
    if (it == shard.entries.end() || it->second.key != key) {
        return false;
    }
    remove_locked(shard, hash);
    bump(counters_.deletes);
    return true;
}

std::optional<std::uint64_t> ShardedCache::ttl_remaining(std::string_view key) {
    validate_key(key);
    const Key hash = hash_key(key);
    Shard& shard = shard_for(hash);
    const std::uint64_t now = clock_->now_ms();
    std::lock_guard lock(shard.mutex);
    expire_locked(shard, now);
    const auto it = shard.entries.find(hash);
    if (it == shard.entries.end() || it->second.key != key) {
        return std::nullopt;
    }
    if (it->second.expires_at_ms == 0) {
        return 0;
    }
    if (it->second.expires_at_ms <= now) {
        return std::nullopt;
    }
    return it->second.expires_at_ms - now;
}

std::string ShardedCache::get_or_load(std::string_view key, const Loader& loader,
                                      std::optional<std::uint64_t> ttl_ms) {
    if (auto cached = get(key)) {
        return *std::move(cached);
    }
    std::promise<std::string> promise;
    std::shared_future<std::string> future;
    bool leader = false;
    {
        std::lock_guard lock(inflight_mutex_);
        const std::string owned(key);
        const auto it = inflight_.find(owned);
        if (it != inflight_.end()) {
            future = it->second;
        } else {
            future = promise.get_future().share();
            inflight_.emplace(owned, future);
            leader = true;
        }
    }
    if (!leader) {
        bump(counters_.coalesced);
        return future.get();  // rethrows the leader's exception
    }
    const auto finish = [&] {
        std::lock_guard lock(inflight_mutex_);
        inflight_.erase(std::string(key));
    };
    try {
        // A previous leader may have stored the value between our miss and our registration.
        std::optional<std::string> value = lookup(key, false);
        if (!value) {
            bump(counters_.loads);
            value = loader(key);
            put(key, *value, ttl_ms);
        }
        promise.set_value(*value);
        finish();
        return *std::move(value);
    } catch (...) {
        bump(counters_.load_failures);
        promise.set_exception(std::current_exception());
        finish();
        throw;
    }
}

std::size_t ShardedCache::expire_now() {
    const std::uint64_t now = clock_->now_ms();
    std::size_t removed = 0;
    for (auto& shard : shards_) {
        std::lock_guard lock(shard->mutex);
        removed += expire_locked(*shard, now);
    }
    return removed;
}

std::size_t ShardedCache::size() const {
    std::size_t total = 0;
    for (const auto& shard : shards_) {
        std::lock_guard lock(shard->mutex);
        total += shard->entries.size();
    }
    return total;
}

CacheStats ShardedCache::stats() const {
    CacheStats s;
    s.hits = counters_.hits.load(kRelaxed);
    s.misses = counters_.misses.load(kRelaxed);
    s.stores = counters_.stores.load(kRelaxed);
    s.evictions = counters_.evictions.load(kRelaxed);
    s.expirations = counters_.expirations.load(kRelaxed);
    s.deletes = counters_.deletes.load(kRelaxed);
    s.oversize_rejections = counters_.oversize.load(kRelaxed);
    s.loads = counters_.loads.load(kRelaxed);
    s.coalesced_loads = counters_.coalesced.load(kRelaxed);
    s.load_failures = counters_.load_failures.load(kRelaxed);
    s.entries = size();
    return s;
}

}  // namespace pcc
