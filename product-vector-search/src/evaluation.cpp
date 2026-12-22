#include "pvs/evaluation.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>

#include "pvs/parallel.hpp"

namespace pvs {

namespace {

using Clock = std::chrono::steady_clock;

SearchRequest request_for(const JudgedQuery& query, const RunOptions& options) {
    return {query.embedding, options.k, options.breadth, query.filter, options.strategy};
}

}  // namespace

void judge(const SearchEngine& engine, std::span<JudgedQuery> queries, std::size_t k,
           unsigned threads) {
    parallel_for(
        0, queries.size(), threads,
        [&](std::size_t i, unsigned) {
            JudgedQuery& query = queries[i];
            query.truth =
                engine.search({query.embedding, k, k, query.filter, Strategy::Exact}).hits;
        },
        4);
}

double recall_of(std::span<const Hit> hits, std::span<const Hit> truth) {
    if (truth.empty()) {
        return 1.0;
    }
    const auto found = std::count_if(truth.begin(), truth.end(), [&](const Hit& wanted) {
        return std::any_of(hits.begin(), hits.end(),
                           [&](const Hit& hit) { return hit.id == wanted.id; });
    });
    return static_cast<double>(found) / static_cast<double>(truth.size());
}

double percentile(std::vector<double>& values, double q) {
    if (values.empty()) {
        return 0.0;
    }
    std::sort(values.begin(), values.end());
    const double rank = std::ceil(q * static_cast<double>(values.size()));
    const auto index = static_cast<std::size_t>(std::max(rank, 1.0)) - 1;
    return values[std::min(index, values.size() - 1)];
}

QualityReport evaluate(const SearchEngine& engine, std::span<const JudgedQuery> queries,
                       const RunOptions& options) {
    QualityReport report;
    if (queries.empty()) {
        return report;
    }
    // One untimed pass warms the caches, so the first configuration measured isn't penalised.
    for (const JudgedQuery& query : queries) {
        static_cast<void>(engine.search(request_for(query, options)));
    }
    std::vector<double> micros;
    micros.reserve(queries.size());
    for (const JudgedQuery& query : queries) {
        const auto start = Clock::now();
        const auto response = engine.search(request_for(query, options));
        micros.push_back(std::chrono::duration<double, std::micro>(Clock::now() - start).count());
        report.mean_us += micros.back();
        report.recall += recall_of(response.hits, query.truth);
        report.short_pages += response.hits.size() < query.truth.size() ? 1.0 : 0.0;
        report.distances += static_cast<double>(response.cost.distances);
        report.fallbacks += response.fell_back ? 1.0 : 0.0;
    }
    const auto count = static_cast<double>(queries.size());
    report.recall /= count;
    report.short_pages /= count;
    report.mean_us /= count;
    report.distances /= count;
    report.fallbacks /= count;
    report.p50_us = percentile(micros, 0.50);
    report.p99_us = percentile(micros, 0.99);
    return report;
}

double throughput(const SearchEngine& engine, std::span<const JudgedQuery> queries,
                  const RunOptions& options, unsigned threads, std::size_t repeats) {
    const std::size_t total = queries.size() * repeats;
    const auto start = Clock::now();
    parallel_for(
        0, total, threads,
        [&](std::size_t i, unsigned) {
            static_cast<void>(engine.search(request_for(queries[i % queries.size()], options)));
        },
        16);
    return static_cast<double>(total) / std::chrono::duration<double>(Clock::now() - start).count();
}

}  // namespace pvs
