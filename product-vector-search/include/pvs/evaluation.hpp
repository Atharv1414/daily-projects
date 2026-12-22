#pragma once

#include <span>
#include <vector>

#include "pvs/engine.hpp"

namespace pvs {

/// One request and its true answer from an exact scan.
struct JudgedQuery {
    std::vector<float> embedding;
    Filter filter;
    std::vector<Hit> truth;
};

struct QualityReport {
    double recall = 0.0;       ///< mean share of the true top k that came back
    double short_pages = 0.0;  ///< share of queries that returned fewer than were available
    double mean_us = 0.0;
    double p50_us = 0.0;
    double p99_us = 0.0;
    double distances = 0.0;  ///< mean distance calculations per query
    double fallbacks = 0.0;  ///< share of queries finished by an exact scan
};

struct RunOptions {
    std::size_t k = 10;
    std::size_t breadth = 64;
    Strategy strategy = Strategy::Auto;
};

/// Fills in `truth` for every query.
void judge(const SearchEngine& engine, std::span<JudgedQuery> queries, std::size_t k,
           unsigned threads);

/// Share of `truth` present in `hits`. An empty truth counts as found.
[[nodiscard]] double recall_of(std::span<const Hit> hits, std::span<const Hit> truth);

/// Runs the queries one at a time and measures them.
[[nodiscard]] QualityReport evaluate(const SearchEngine& engine,
                                     std::span<const JudgedQuery> queries,
                                     const RunOptions& options);

/// Queries per second with `threads` clients at once.
[[nodiscard]] double throughput(const SearchEngine& engine, std::span<const JudgedQuery> queries,
                                const RunOptions& options, unsigned threads, std::size_t repeats);

/// `q` in [0, 1]; sorts `values`. Nearest-rank.
[[nodiscard]] double percentile(std::vector<double>& values, double q);

}  // namespace pvs
