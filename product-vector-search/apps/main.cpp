#include <algorithm>
#include <atomic>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <functional>
#include <iostream>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>

#include "pvs/catalogue.hpp"
#include "pvs/evaluation.hpp"
#include "pvs/ivf.hpp"
#include "pvs/snapshot.hpp"

namespace {

using Clock = std::chrono::steady_clock;

class Options {
  public:
    Options(int argc, char** argv) {
        for (int i = 2; i < argc; ++i) {
            const std::string_view key = argv[i];
            if (!key.starts_with("--")) {
                throw std::invalid_argument("unexpected argument " + std::string(key));
            }
            const bool has_value = i + 1 < argc && !std::string_view(argv[i + 1]).starts_with("--");
            values_[std::string(key.substr(2))] = has_value ? argv[++i] : "";
        }
    }
    [[nodiscard]] bool has(const std::string& key) const { return values_.contains(key); }
    [[nodiscard]] std::string text(const std::string& key, const std::string& fallback) const {
        const auto found = values_.find(key);
        return found == values_.end() ? fallback : found->second;
    }
    [[nodiscard]] std::size_t number(const std::string& key, std::size_t fallback) const {
        const auto found = values_.find(key);
        if (found == values_.end()) {
            return fallback;
        }
        std::size_t value = 0;
        const std::string& text = found->second;
        const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
        if (error != std::errc{} || end != text.data() + text.size()) {
            throw std::invalid_argument("--" + key + " needs a whole number, got '" + text + "'");
        }
        return value;
    }

  private:
    std::map<std::string, std::string> values_;
};

double seconds_since(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

unsigned threads_from(const Options& options) {
    return static_cast<unsigned>(
        options.number("threads", std::max(1U, std::thread::hardware_concurrency())));
}

pvs::Catalogue catalogue_from(const Options& options) {
    return pvs::Catalogue({options.number("products", 100'000), options.number("dim", 96),
                           options.number("seed", 2026)});
}

pvs::EngineConfig config_from(const Options& options, const pvs::Catalogue& catalogue) {
    pvs::EngineConfig config;
    config.dim = catalogue.options().dim;
    config.graph.max_links = static_cast<std::uint32_t>(options.number("links", 16));
    config.graph.build_breadth = static_cast<std::uint32_t>(options.number("build-breadth", 200));
    config.quantised = options.has("quantised");
    return config;
}

pvs::SearchEngine build(const pvs::EngineConfig& config, const pvs::Catalogue& catalogue,
                        unsigned threads) {
    pvs::SearchEngine engine(config);
    const auto start = Clock::now();
    engine.bulk_load(catalogue.products(), threads);
    std::printf("Built %s index of %zu products x %zu dimensions in %.1f s on %u threads\n",
                config.quantised ? "a quantised" : "an", catalogue.products().size(), config.dim,
                seconds_since(start), threads);
    return engine;
}

using FilterFor = std::function<pvs::Filter(const pvs::Product&, pvs::Rng&)>;

std::vector<pvs::JudgedQuery> make_queries(const pvs::Catalogue& catalogue, std::size_t count,
                                           std::uint64_t seed, const FilterFor& filter) {
    pvs::Rng rng(seed);
    std::vector<pvs::JudgedQuery> queries;
    for (std::size_t i = 0; i < count; ++i) {
        const auto& products = catalogue.products();
        const auto& source = products[rng.below(static_cast<std::uint32_t>(products.size()))];
        queries.push_back({catalogue.photo_of(source, rng), filter(source, rng), {}});
    }
    return queries;
}

pvs::Filter no_filter(const pvs::Product& /*source*/, pvs::Rng& /*rng*/) { return {}; }

void print_quality(const std::string& label, const pvs::QualityReport& report) {
    std::printf("  %-26s %7.1f%% %8.0f %8.0f %8.0f %10.0f\n", label.c_str(), 100.0 * report.recall,
                report.mean_us, report.p50_us, report.p99_us, report.distances);
}

void run_recall(const Options& options) {
    const auto catalogue = catalogue_from(options);
    const unsigned threads = threads_from(options);
    auto config = config_from(options, catalogue);
    config.quantised = false;
    const auto engine = build(config, catalogue, threads);
    config.quantised = true;
    const auto small = build(config, catalogue, threads);
    const auto stats = small.stats();
    std::printf("Memory: vectors %.1f MB, one-byte codes %.1f MB, graph %.1f MB\n",
                static_cast<double>(stats.vector_bytes) / 1e6,
                static_cast<double>(stats.code_bytes) / 1e6,
                static_cast<double>(stats.graph_bytes) / 1e6);

    auto queries = make_queries(catalogue, options.number("queries", 1000), 99, no_filter);
    pvs::judge(engine, queries, 10, threads);
    std::printf("\nRecall@10 and latency over %zu shopper photos, one at a time, no filter\n",
                queries.size());
    std::printf("  %-26s %8s %8s %8s %8s %10s\n", "index", "recall", "mean us", "p50 us", "p99 us",
                "distances");
    print_quality("exact scan", pvs::evaluate(engine, queries, {10, 10, pvs::Strategy::Exact}));

    const auto start = Clock::now();
    const pvs::IvfIndex ivf(engine.state().vectors, {}, threads);
    const double ivf_seconds = seconds_since(start);
    const pvs::CompiledFilter anything(engine.state().attributes, {});
    for (const std::size_t probes : {2U, 4U, 8U, 16U, 32U}) {
        pvs::QualityReport report;
        std::vector<double> micros;
        for (const auto& query : queries) {
            pvs::SearchCost cost;
            auto unit = query.embedding;
            static_cast<void>(pvs::normalise(unit));
            const auto begin = Clock::now();
            const auto found = ivf.search(unit.data(), 10, probes, anything, cost);
            micros.push_back(seconds_since(begin) * 1e6);
            std::vector<pvs::Hit> hits;
            for (const auto& neighbour : found) {
                hits.push_back({engine.state().ids[neighbour.id], neighbour.distance});
            }
            report.recall +=
                pvs::recall_of(hits, query.truth) / static_cast<double>(queries.size());
            report.mean_us += micros.back() / static_cast<double>(queries.size());
            report.distances +=
                static_cast<double>(cost.distances) / static_cast<double>(queries.size());
        }
        report.p50_us = pvs::percentile(micros, 0.5);
        report.p99_us = pvs::percentile(micros, 0.99);
        print_quality("IVF-256, probes " + std::to_string(probes), report);
    }
    for (const bool quantised : {false, true}) {
        for (const std::size_t breadth : {16U, 32U, 64U, 128U, 256U}) {
            print_quality(
                (quantised ? "HNSW + codes, breadth " : "HNSW, breadth ") + std::to_string(breadth),
                pvs::evaluate(quantised ? small : engine, queries,
                              {10, breadth, pvs::Strategy::Navigate}));
        }
    }
    std::printf("  (IVF trained in %.1f s)\n", ivf_seconds);

    std::printf("\nThroughput, HNSW breadth 64\n");
    for (const unsigned clients : {1U, 2U, 4U, 8U}) {
        const pvs::RunOptions run{10, 64, pvs::Strategy::Navigate};
        std::printf("  %u clients: %8.0f queries/s full vectors, %8.0f with codes\n", clients,
                    pvs::throughput(engine, queries, run, clients, 10),
                    pvs::throughput(small, queries, run, clients, 10));
    }
}

void run_filters(const Options& options) {
    const auto catalogue = catalogue_from(options);
    const unsigned threads = threads_from(options);
    const auto engine = build(config_from(options, catalogue), catalogue, threads);
    const auto count = options.number("queries", 400);
    const std::size_t breadth = options.number("breadth", 64);

    const std::vector<std::pair<std::string, FilterFor>> scenarios{
        {"in stock",
         [](const pvs::Product&, pvs::Rng&) {
             pvs::Filter filter;
             filter.in_stock_only = true;
             return filter;
         }},
        {"under the median price",
         [](const pvs::Product&, pvs::Rng&) {
             pvs::Filter filter;
             filter.max_price_pence = 4'500;
             return filter;
         }},
        {"six named brands",
         [](const pvs::Product&, pvs::Rng& rng) {
             pvs::Filter filter;
             for (int i = 0; i < 6; ++i) {
                 filter.brands.push_back(
                     static_cast<std::uint16_t>(rng.below(pvs::Catalogue::brand_count())));
             }
             return filter;
         }},
        {"same category",
         [](const pvs::Product& source, pvs::Rng&) {
             pvs::Filter filter;
             filter.category = source.attributes.category;
             return filter;
         }},
        {"same category, +/-20% price",
         [](const pvs::Product& source, pvs::Rng&) {
             pvs::Filter filter;
             filter.category = source.attributes.category;
             filter.min_price_pence = source.attributes.price_pence * 8 / 10;
             filter.max_price_pence = source.attributes.price_pence * 12 / 10;
             filter.in_stock_only = true;
             return filter;
         }},
        {"a different category",
         [](const pvs::Product& source, pvs::Rng& rng) {
             pvs::Filter filter;
             const auto categories = pvs::Catalogue::category_count();
             filter.category = static_cast<std::uint16_t>(
                 (source.attributes.category + 1U + rng.below(categories - 1U)) % categories);
             return filter;
         }},
        {"one brand, one category",
         [](const pvs::Product& source, pvs::Rng&) {
             pvs::Filter filter;
             filter.category = source.attributes.category;
             filter.brands = {source.attributes.brand};
             return filter;
         }},
    };

    for (const auto& [name, make_filter] : scenarios) {
        auto queries = make_queries(catalogue, count, 7, make_filter);
        pvs::judge(engine, queries, 10, threads);
        double selectivity = 0.0;
        std::map<std::string_view, std::size_t> plans;
        for (const auto& query : queries) {
            const pvs::CompiledFilter accept(engine.state().attributes, query.filter);
            selectivity += static_cast<double>(accept.matches().size()) /
                           static_cast<double>(engine.state().ids.size() * queries.size());
            ++plans[pvs::to_string(
                engine.search({query.embedding, 10, breadth, query.filter}).plan.strategy)];
        }
        std::printf("\n%s: %.2f%% of the catalogue matches\n", name.c_str(), 100.0 * selectivity);
        std::printf("  %-14s %8s %12s %9s %9s %10s\n", "strategy", "recall", "short pages",
                    "mean us", "p99 us", "distances");
        for (const auto strategy :
             {pvs::Strategy::PostFilter, pvs::Strategy::Navigate, pvs::Strategy::TwoHop,
              pvs::Strategy::Exact, pvs::Strategy::Auto}) {
            const auto report = pvs::evaluate(engine, queries, {10, breadth, strategy});
            std::printf("  %-14s %7.1f%% %11.1f%% %9.0f %9.0f %10.0f",
                        std::string(pvs::to_string(strategy)).c_str(), 100.0 * report.recall,
                        100.0 * report.short_pages, report.mean_us, report.p99_us,
                        report.distances);
            if (strategy == pvs::Strategy::Auto) {
                std::printf("  ");
                for (const auto& [plan, times] : plans) {
                    std::printf(" %s %zu", std::string(plan).c_str(), times);
                }
                std::printf(", fell back %.1f%%", 100.0 * report.fallbacks);
            }
            std::printf("\n");
        }
    }
}

void run_churn(const Options& options) {
    const auto catalogue = catalogue_from(options);
    const unsigned threads = threads_from(options);
    const auto config = config_from(options, catalogue);
    auto engine = build(config, catalogue, threads);
    const std::size_t total = catalogue.products().size();
    const std::size_t batch = total / 10;
    auto queries = make_queries(catalogue, options.number("queries", 500), 5, no_filter);

    const auto line = [&](const std::string& label) {
        pvs::judge(engine, queries, 10, threads);
        const auto report = pvs::evaluate(engine, queries, {10, 64, pvs::Strategy::Navigate});
        const auto stats = engine.stats();
        std::printf("  %-34s %8zu %8zu %7.1f%% %8.0f %6zu\n", label.c_str(), stats.live,
                    stats.tombstones, 100.0 * report.recall, report.mean_us,
                    engine.state().graph.unreachable().size());
    };
    std::printf("\n  %-34s %8s %8s %8s %8s %6s\n", "after", "live", "hidden", "recall", "mean us",
                "lost");
    line("bulk build");
    std::vector<pvs::Product> current = catalogue.products();
    double insert_seconds = 0.0;
    double compact_seconds = 0.0;
    for (std::size_t round = 0; round < 5; ++round) {
        for (std::size_t i = round * batch; i < (round + 1) * batch; ++i) {
            engine.remove(current[i].id);
        }
        const std::string name = "round " + std::to_string(round + 1);
        line(name + ": 10% delisted");
        auto start = Clock::now();
        engine.compact();
        compact_seconds += seconds_since(start);
        start = Clock::now();
        for (std::size_t i = round * batch; i < (round + 1) * batch; ++i) {
            current[i] = catalogue.make_product(10'000'000 + i);
            engine.upsert(current[i]);
        }
        insert_seconds += seconds_since(start);
        line(name + ": repaired, 10% new");
    }
    pvs::SearchEngine rebuilt(config);
    const auto start = Clock::now();
    rebuilt.bulk_load(current, threads);
    const double rebuild_seconds = seconds_since(start);
    std::swap(engine, rebuilt);
    line("the same products, rebuilt");
    std::printf(
        "\nRepair: %.0f us per delisted product. Insert: %.0f us per product. Rebuild: %.1f s on "
        "%u threads.\n",
        1e6 * compact_seconds / static_cast<double>(5 * batch),
        1e6 * insert_seconds / static_cast<double>(5 * batch), rebuild_seconds, threads);
}

void run_mixed(const Options& options) {
    const auto catalogue = catalogue_from(options);
    auto engine = build(config_from(options, catalogue), catalogue, threads_from(options));
    const auto queries = make_queries(catalogue, 1000, 3, no_filter);
    std::printf("\n4 searching threads for 3 s each, breadth 64\n");
    std::printf("  %-32s %10s %9s %9s %10s\n", "writer", "queries/s", "p50 us", "p99 us",
                "writes/s");
    for (const std::string_view writer : {"none", "price and stock updates", "new products"}) {
        std::atomic<bool> stop{false};
        std::atomic<std::size_t> writes{0};
        std::vector<std::vector<double>> latency(4);
        {
            std::vector<std::jthread> readers;
            for (std::size_t r = 0; r < latency.size(); ++r) {
                readers.emplace_back([&, r] {
                    for (std::size_t i = r * 250; !stop; ++i) {
                        const auto start = Clock::now();
                        static_cast<void>(
                            engine.search({queries[i % queries.size()].embedding, 10, 64, {}}));
                        latency[r].push_back(seconds_since(start) * 1e6);
                    }
                });
            }
            const std::jthread writing([&] {
                for (std::size_t i = 0; !stop && writer != "none"; ++i) {
                    if (writer == "new products") {
                        engine.upsert(catalogue.make_product(20'000'000 + i));
                        std::this_thread::sleep_for(std::chrono::milliseconds(4));
                    } else {
                        const auto& product = catalogue.products()[i % catalogue.products().size()];
                        auto attributes = product.attributes;
                        attributes.price_pence += 1;
                        engine.update_attributes(product.id, attributes);
                        std::this_thread::sleep_for(std::chrono::microseconds(200));
                    }
                    ++writes;
                }
            });
            std::this_thread::sleep_for(std::chrono::seconds(3));
            stop = true;
        }
        std::vector<double> all;
        for (const auto& part : latency) {
            all.insert(all.end(), part.begin(), part.end());
        }
        std::printf("  %-32s %10.0f %9.0f %9.0f %10.0f\n", std::string(writer).c_str(),
                    static_cast<double>(all.size()) / 3.0, pvs::percentile(all, 0.5),
                    pvs::percentile(all, 0.99), static_cast<double>(writes.load()) / 3.0);
    }
}

void run_search(const Options& options) {
    pvs::Filter filter;
    if (options.has("category")) {
        const int category = pvs::Catalogue::find_category(options.text("category", ""));
        if (category < 0) {
            throw std::invalid_argument("unknown category " + options.text("category", ""));
        }
        filter.category = static_cast<std::uint16_t>(category);
    }
    if (options.has("max-price")) {
        filter.max_price_pence = static_cast<std::int32_t>(
            std::min<std::size_t>(options.number("max-price", 0), 1'000'000) * 100);
    }
    filter.in_stock_only = options.has("in-stock");

    const std::size_t k = options.number("k", 5);
    const auto catalogue = catalogue_from(options);
    std::optional<pvs::SearchEngine> engine;
    if (options.has("index")) {
        const auto start = Clock::now();
        engine = pvs::SearchEngine::load(options.text("index", ""));
        std::printf("Loaded %zu products in %.2f s\n", engine->stats().live, seconds_since(start));
        if (engine->state().config.dim != catalogue.options().dim) {
            throw std::invalid_argument("the index and the catalogue have different dimensions");
        }
    } else {
        engine = build(config_from(options, catalogue), catalogue, threads_from(options));
    }

    const std::size_t like = options.number("like", 4242);
    if (like == 0 || like > catalogue.products().size()) {
        throw std::invalid_argument("--like must be a product number in the catalogue");
    }
    const auto& source = catalogue.products()[like - 1];
    const auto describe = [](pvs::ProductId id, const pvs::Attributes& row) {
        std::printf("#%-7llu %-13s %-16s GBP %8.2f  %s", static_cast<unsigned long long>(id),
                    pvs::Catalogue::category_name(row.category).c_str(),
                    pvs::Catalogue::brand_name(row.brand).c_str(),
                    static_cast<double>(row.price_pence) / 100.0,
                    row.in_stock ? "in stock" : "sold out");
    };

    pvs::Rng rng(like);
    const auto photo = catalogue.photo_of(source, rng);
    const auto start = Clock::now();
    const auto response = engine->search({photo, k, 64, filter});
    const double micros = seconds_since(start) * 1e6;
    std::printf("\nA shopper photographs\n      ");
    describe(source.id, source.attributes);
    std::printf("\n\nClosest matches\n");
    for (std::size_t i = 0; i < response.hits.size(); ++i) {
        const auto& hit = response.hits[i];
        std::printf("  %2zu. ", i + 1);
        describe(hit.id, engine->find(hit.id).value());
        std::printf("  similarity %.3f\n", 1.0 - static_cast<double>(hit.distance) / 2.0);
    }
    std::printf("\nPlan: %s (about %.1f%% of products match), %llu distances, %.0f us\n",
                std::string(pvs::to_string(response.plan.strategy)).c_str(),
                100.0 * response.plan.selectivity,
                static_cast<unsigned long long>(response.cost.distances), micros);
}

void run_build(const Options& options) {
    const auto catalogue = catalogue_from(options);
    const auto engine = build(config_from(options, catalogue), catalogue, threads_from(options));
    const std::string path = options.text("out", "catalogue.pvs");
    const auto start = Clock::now();
    engine.save(path);
    std::printf("Saved %s: %.1f MB in %.2f s\n", path.c_str(),
                static_cast<double>(std::filesystem::file_size(path)) / 1e6, seconds_since(start));
}

constexpr std::string_view kUsage = R"(pvs: filtered vector search for a product catalogue

  pvs search  [--like N] [--category NAME] [--max-price POUNDS] [--in-stock] [--k N] [--index FILE]
  pvs build   [--out FILE] [--quantised]
  pvs recall  [--queries N]                 graph against exact scan and IVF
  pvs filters [--queries N] [--breadth N]   filter strategies and the planner
  pvs churn   [--queries N]                 delist, repair, restock, compare with a rebuild
  pvs mixed                                 searches while products change

Every command takes --products N, --dim N, --seed N, --threads N, --links N, --build-breadth N.
)";

}  // namespace

int main(int argc, char** argv) {
    const std::map<std::string_view, void (*)(const Options&)> commands{
        {"search", run_search},   {"build", run_build}, {"recall", run_recall},
        {"filters", run_filters}, {"churn", run_churn}, {"mixed", run_mixed}};
    try {
        const auto command = commands.find(argc > 1 ? argv[1] : "");
        if (command == commands.end()) {
            std::cout << kUsage;
            return argc > 1 && std::string_view(argv[1]) != "--help" ? 2 : 0;
        }
        command->second(Options(argc, argv));
    } catch (const std::exception& error) {
        std::cerr << "error: " << error.what() << '\n';
        return 1;
    }
    return 0;
}
