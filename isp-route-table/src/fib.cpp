#include "rte/fib.hpp"

#include <chrono>
#include <stdexcept>
#include <thread>
#include <utility>

namespace rte {

namespace {

double micros_since(std::chrono::steady_clock::time_point start) {
    return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - start)
        .count();
}

}  // namespace

Fib::Fib() : active_(std::make_shared<Dir24_8>()), spare_(std::make_shared<Dir24_8>()) {}

Fib::View Fib::acquire() const {
    const std::lock_guard lock(publish_mutex_);
    return View{active_, version_.load(std::memory_order_relaxed)};
}

void Fib::apply_to(Dir24_8& table, std::span<const FibChange> changes, std::size_t& writes) {
    for (const auto& change : changes) {
        if (change.new_next_hop == kNoRoute) {
            table.erase(change.prefix, trie_);
        } else if (!table.insert(change.prefix, change.new_next_hop)) {
            throw std::length_error("FIB: DIR-24-8 out of second-level groups");
        }
        writes += table.last_write_count();
    }
}

FibApplyStats Fib::apply(std::span<const FibChange> changes) {
    const auto start = std::chrono::steady_clock::now();
    FibApplyStats stats;
    stats.changes = changes.size();
    if (changes.empty()) {
        return stats;
    }
    // 1. Bring the authoritative trie to the batch's end state. DIR-24-8
    //    deletes look up the covering route here, so it must already be final;
    //    the batch holds each prefix once, so the order inside it is free.
    for (const auto& change : changes) {
        if (change.new_next_hop == kNoRoute) {
            (void)trie_.erase(change.prefix);
        } else {
            (void)trie_.insert(change.prefix, change.new_next_hop);
        }
    }
    // 2. Write the spare copy. No reader can see it.
    apply_to(*spare_, changes, stats.entries_written);
    // 3. Publish: new readers now get the updated copy.
    {
        const std::lock_guard lock(publish_mutex_);
        std::swap(active_, spare_);
        version_.fetch_add(1, std::memory_order_relaxed);
    }
    // 4. Wait for readers still holding the old copy, then catch it up.
    const auto drain_start = std::chrono::steady_clock::now();
    while (spare_.use_count() > 1) {
        std::this_thread::yield();
    }
    std::atomic_thread_fence(std::memory_order_acquire);
    stats.drain_us = micros_since(drain_start);
    apply_to(*spare_, changes, stats.entries_written);
    stats.apply_us = micros_since(start);
    return stats;
}

void Fib::load(const Rib& rib) {
    BinaryTrie fresh;
    rib.for_each_best([&](const Prefix& p, NextHopIndex nh) { (void)fresh.insert(p, nh); });
    trie_ = std::move(fresh);
    auto built = std::make_shared<Dir24_8>(Dir24_8::build(trie_));
    {
        const std::lock_guard lock(publish_mutex_);
        std::swap(active_, built);
        version_.fetch_add(1, std::memory_order_relaxed);
    }
    while (built.use_count() > 1) {
        std::this_thread::yield();
    }
    *built = *active_;  // the spare becomes a copy of the published table
    spare_ = std::move(built);
}

bool Fib::copies_identical() const {
    const std::lock_guard lock(publish_mutex_);
    return *active_ == *spare_;
}

}  // namespace rte
