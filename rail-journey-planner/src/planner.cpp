#include "rjp/planner.hpp"

#include <algorithm>
#include <atomic>
#include <thread>

#include "rjp/csa.hpp"
#include "rjp/raptor.hpp"

namespace rjp {
namespace {

/// Runs one algorithm with per-thread scratch buffers.
class Worker {
  public:
    Worker(const Network& net, Algorithm algo) : algo_(algo), csa_(net), raptor_(net) {}

    std::optional<Journey> run(const Query& q) {
        if (algo_ == Algorithm::Csa) {
            return csa_.earliest_arrival(q);
        }
        auto pareto = raptor_.pareto(q);
        if (pareto.empty()) {
            return std::nullopt;
        }
        return std::move(pareto.back());  // earliest arrival
    }

  private:
    Algorithm algo_;
    ConnectionScan csa_;
    Raptor raptor_;
};

}  // namespace

JourneyPlanner::JourneyPlanner(Network initial)
    : snap_{std::make_shared<const Network>(std::move(initial)), 1} {}

std::uint64_t JourneyPlanner::publish(Network next) {
    auto fresh = std::make_shared<const Network>(std::move(next));
    const std::scoped_lock lock(mutex_);
    snap_.network = std::move(fresh);
    return ++snap_.version;
}

JourneyPlanner::Snapshot JourneyPlanner::current() const {
    const std::scoped_lock lock(mutex_);
    return snap_;
}

std::shared_ptr<const Network> JourneyPlanner::snapshot() const { return current().network; }

std::uint64_t JourneyPlanner::version() const { return current().version; }

std::optional<Journey> JourneyPlanner::plan(const Query& q, Algorithm algo) const {
    const auto snap = current();
    if (q.from >= snap.network->station_count() || q.to >= snap.network->station_count()) {
        return std::nullopt;
    }
    Worker worker(*snap.network, algo);
    return worker.run(q);
}

BatchResult JourneyPlanner::plan_batch(std::span<const Query> queries, unsigned threads,
                                       Algorithm algo) const {
    const auto snap = current();
    BatchResult result;
    result.snapshot_version = snap.version;
    result.journeys.resize(queries.size());
    if (queries.empty()) {
        return result;
    }
    if (threads == 0) {
        threads = std::max(1U, std::thread::hardware_concurrency());
    }
    threads = std::min<unsigned>(threads, static_cast<unsigned>(queries.size()));

    std::atomic<std::size_t> next{0};
    const Network& net = *snap.network;
    auto body = [&] {
        Worker worker(net, algo);
        constexpr std::size_t kChunk = 16;
        for (;;) {
            const std::size_t begin = next.fetch_add(kChunk, std::memory_order_relaxed);
            if (begin >= queries.size()) {
                return;
            }
            const std::size_t end = std::min(queries.size(), begin + kChunk);
            for (std::size_t i = begin; i < end; ++i) {
                const auto& q = queries[i];
                if (q.from < net.station_count() && q.to < net.station_count()) {
                    result.journeys[i] = worker.run(q);  // each slot written by one thread
                }
            }
        }
    };
    {
        std::vector<std::jthread> pool;
        pool.reserve(threads - 1);
        for (unsigned t = 1; t < threads; ++t) {
            pool.emplace_back(body);
        }
        body();
    }  // jthreads join here
    return result;
}

}  // namespace rjp
