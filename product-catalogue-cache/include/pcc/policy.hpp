#pragma once

#include <cstddef>
#include <memory>
#include <optional>
#include <string_view>
#include <vector>

#include "pcc/frequency_sketch.hpp"
#include "pcc/lru_list.hpp"
#include "pcc/types.hpp"

namespace pcc {

/// The contract between storage (or the simulator) and an eviction policy. Storage owns the
/// values; the policy only tracks which keys are resident and which to drop next.
///
/// Call sequence for one request: `contains` -> `on_hit`, or `on_miss` and then (when the value
/// has been fetched) `on_insert`. `on_remove` reports deletes and expiries.
class EvictionPolicy {
  public:
    EvictionPolicy() = default;
    EvictionPolicy(const EvictionPolicy&) = delete;
    EvictionPolicy& operator=(const EvictionPolicy&) = delete;
    EvictionPolicy(EvictionPolicy&&) = delete;
    EvictionPolicy& operator=(EvictionPolicy&&) = delete;
    virtual ~EvictionPolicy() = default;

    [[nodiscard]] virtual bool contains(Key key) const = 0;
    virtual void on_hit(Key key) = 0;
    virtual void on_miss(Key key) = 0;
    /// Precondition: !contains(key).
    [[nodiscard]] virtual InsertOutcome on_insert(Key key) = 0;
    virtual void on_remove(Key key) = 0;
    [[nodiscard]] virtual std::size_t size() const = 0;
    [[nodiscard]] virtual std::size_t capacity() const = 0;
    [[nodiscard]] virtual std::string_view name() const = 0;
};

enum class PolicyKind { Lru, Slru, Arc, WTinyLfu };

[[nodiscard]] std::string_view to_string(PolicyKind kind) noexcept;
[[nodiscard]] std::optional<PolicyKind> parse_policy_kind(std::string_view text) noexcept;
[[nodiscard]] std::vector<PolicyKind> all_policy_kinds();
[[nodiscard]] std::unique_ptr<EvictionPolicy> make_policy(PolicyKind kind, std::size_t capacity);

/// Classic least-recently-used.
class LruPolicy final : public EvictionPolicy {
  public:
    explicit LruPolicy(std::size_t capacity);
    [[nodiscard]] bool contains(Key key) const override { return list_.contains(key); }
    void on_hit(Key key) override { list_.touch(key); }
    void on_miss(Key /*key*/) override {}
    [[nodiscard]] InsertOutcome on_insert(Key key) override;
    void on_remove(Key key) override { list_.erase(key); }
    [[nodiscard]] std::size_t size() const override { return list_.size(); }
    [[nodiscard]] std::size_t capacity() const override { return capacity_; }
    [[nodiscard]] std::string_view name() const override { return "LRU"; }

  private:
    std::size_t capacity_;
    LruList list_;
};

/// Segmented LRU: new keys enter a probation segment and are promoted to a protected segment
/// (80% of capacity) on their second hit, so a single scan cannot flush proven keys.
class SlruSegments {
  public:
    SlruSegments(std::size_t capacity, double protected_ratio);
    [[nodiscard]] bool contains(Key key) const {
        return probation_.contains(key) || protected_.contains(key);
    }
    void on_hit(Key key);
    void add_to_probation(Key key) { probation_.push_front(key); }
    /// The key that would be evicted next (LRU of probation, else LRU of protected).
    [[nodiscard]] std::optional<Key> victim() const;
    void remove(Key key);
    [[nodiscard]] std::size_t size() const { return probation_.size() + protected_.size(); }
    [[nodiscard]] std::size_t capacity() const noexcept { return capacity_; }
    [[nodiscard]] std::size_t protected_size() const { return protected_.size(); }
    [[nodiscard]] bool in_protected(Key key) const { return protected_.contains(key); }

  private:
    std::size_t capacity_;
    std::size_t protected_capacity_;
    LruList probation_;
    LruList protected_;
};

class SlruPolicy final : public EvictionPolicy {
  public:
    explicit SlruPolicy(std::size_t capacity, double protected_ratio = 0.8);
    [[nodiscard]] bool contains(Key key) const override { return segments_.contains(key); }
    void on_hit(Key key) override { segments_.on_hit(key); }
    void on_miss(Key /*key*/) override {}
    [[nodiscard]] InsertOutcome on_insert(Key key) override;
    void on_remove(Key key) override { segments_.remove(key); }
    [[nodiscard]] std::size_t size() const override { return segments_.size(); }
    [[nodiscard]] std::size_t capacity() const override { return segments_.capacity(); }
    [[nodiscard]] std::string_view name() const override { return "SLRU"; }
    [[nodiscard]] bool in_protected(Key key) const { return segments_.in_protected(key); }

  private:
    SlruSegments segments_;
};

/// Adaptive Replacement Cache (Megiddo and Modha, 2003). Two resident lists (seen once, seen
/// more than once) plus two ghost lists of recently evicted keys; ghost hits move the target
/// split `p` towards whichever list would have kept the key.
class ArcPolicy final : public EvictionPolicy {
  public:
    explicit ArcPolicy(std::size_t capacity);
    [[nodiscard]] bool contains(Key key) const override {
        return t1_.contains(key) || t2_.contains(key);
    }
    void on_hit(Key key) override;
    void on_miss(Key /*key*/) override {}
    [[nodiscard]] InsertOutcome on_insert(Key key) override;
    void on_remove(Key key) override;
    [[nodiscard]] std::size_t size() const override { return t1_.size() + t2_.size(); }
    [[nodiscard]] std::size_t capacity() const override { return capacity_; }
    [[nodiscard]] std::string_view name() const override { return "ARC"; }
    [[nodiscard]] std::size_t target_recency() const noexcept { return p_; }
    [[nodiscard]] std::size_t ghost_size() const { return b1_.size() + b2_.size(); }

  private:
    std::optional<Key> replace(bool key_in_b2);

    std::size_t capacity_;
    std::size_t p_{0};
    LruList t1_, t2_, b1_, b2_;
};

/// Window TinyLFU (Einziger, Friedman and Manes, 2017). New keys land in a small LRU window
/// (1% of capacity). When the window overflows, its LRU key competes with the main SLRU's victim
/// and only the one the frequency sketch says is more popular stays. This keeps catalogue
/// best-sellers resident through crawler scans while the window still catches bursts.
class WTinyLfuPolicy final : public EvictionPolicy {
  public:
    explicit WTinyLfuPolicy(std::size_t capacity, double window_ratio = 0.01);
    [[nodiscard]] bool contains(Key key) const override {
        return window_.contains(key) || main_.contains(key);
    }
    void on_hit(Key key) override;
    void on_miss(Key key) override { sketch_.increment(key); }
    [[nodiscard]] InsertOutcome on_insert(Key key) override;
    void on_remove(Key key) override;
    [[nodiscard]] std::size_t size() const override { return window_.size() + main_.size(); }
    [[nodiscard]] std::size_t capacity() const override { return capacity_; }
    [[nodiscard]] std::string_view name() const override { return "W-TinyLFU"; }

    [[nodiscard]] const FrequencySketch& sketch() const noexcept { return sketch_; }
    [[nodiscard]] std::size_t window_capacity() const noexcept { return window_capacity_; }
    [[nodiscard]] bool in_window(Key key) const { return window_.contains(key); }
    [[nodiscard]] std::uint64_t admissions() const noexcept { return admissions_; }
    [[nodiscard]] std::uint64_t rejections() const noexcept { return rejections_; }

  private:
    std::size_t capacity_;
    std::size_t window_capacity_;
    LruList window_;
    SlruSegments main_;
    FrequencySketch sketch_;
    std::uint64_t admissions_{0};
    std::uint64_t rejections_{0};
};

}  // namespace pcc
