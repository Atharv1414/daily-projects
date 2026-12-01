#include "pcc/simulator.hpp"

#include <chrono>
#include <limits>
#include <set>
#include <stdexcept>
#include <unordered_map>
#include <utility>

namespace pcc {

SimulationResult simulate(EvictionPolicy& policy, std::span<const Key> trace) {
    SimulationResult result;
    result.policy = std::string(policy.name());
    result.capacity = policy.capacity();
    const auto start = std::chrono::steady_clock::now();
    for (const Key key : trace) {
        ++result.requests;
        if (policy.contains(key)) {
            ++result.hits;
            policy.on_hit(key);
            continue;
        }
        policy.on_miss(key);
        const InsertOutcome outcome = policy.on_insert(key);
        if (outcome.evicted) {
            ++result.evictions;
        }
    }
    const auto elapsed = std::chrono::steady_clock::now() - start;
    if (!trace.empty()) {
        result.nanos_per_request =
            static_cast<double>(
                std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count()) /
            static_cast<double>(trace.size());
    }
    return result;
}

SimulationResult simulate_optimal(std::span<const Key> trace, std::size_t capacity) {
    if (capacity == 0) {
        throw std::invalid_argument("cache capacity must be at least 1");
    }
    constexpr std::size_t kNever = std::numeric_limits<std::size_t>::max();
    // next_use[i] = index of the next request for trace[i], or kNever.
    std::vector<std::size_t> next_use(trace.size(), kNever);
    {
        std::unordered_map<Key, std::size_t> seen;
        for (std::size_t i = trace.size(); i-- > 0;) {
            const auto it = seen.find(trace[i]);
            if (it != seen.end()) {
                next_use[i] = it->second;
            }
            seen[trace[i]] = i;
        }
    }

    SimulationResult result;
    result.policy = "Belady OPT";
    result.capacity = capacity;
    std::set<std::pair<std::size_t, Key>> by_next_use;
    std::unordered_map<Key, std::size_t> resident;  // key -> its entry's next use
    for (std::size_t i = 0; i < trace.size(); ++i) {
        const Key key = trace[i];
        ++result.requests;
        const auto it = resident.find(key);
        if (it != resident.end()) {
            ++result.hits;
            by_next_use.erase({it->second, key});
            it->second = next_use[i];
            by_next_use.insert({next_use[i], key});
            continue;
        }
        if (resident.size() >= capacity) {
            const auto furthest = std::prev(by_next_use.end());
            if (furthest->first < next_use[i]) {
                continue;  // bypass: the new key is needed later than anything resident
            }
            resident.erase(furthest->second);
            by_next_use.erase(furthest);
            ++result.evictions;
        }
        resident.emplace(key, next_use[i]);
        by_next_use.insert({next_use[i], key});
    }
    return result;
}

std::vector<SimulationResult> compare_policies(std::span<const Key> trace, std::size_t capacity) {
    std::vector<SimulationResult> results;
    for (const PolicyKind kind : all_policy_kinds()) {
        auto policy = make_policy(kind, capacity);
        results.push_back(simulate(*policy, trace));
    }
    results.push_back(simulate_optimal(trace, capacity));
    return results;
}

}  // namespace pcc
