#include "pcc/workload.hpp"

#include <deque>
#include <stdexcept>

#include "pcc/hash.hpp"
#include "pcc/random.hpp"

namespace pcc {

std::string_view to_string(Workload workload) noexcept {
    switch (workload) {
        case Workload::Steady:
            return "steady";
        case Workload::FlashSale:
            return "flash-sale";
        case Workload::Crawler:
            return "crawler";
        case Workload::Browsing:
            return "browsing";
    }
    return "unknown";
}

std::optional<Workload> parse_workload(std::string_view text) noexcept {
    for (const Workload workload : all_workloads()) {
        if (to_string(workload) == text) {
            return workload;
        }
    }
    return std::nullopt;
}

std::vector<Workload> all_workloads() {
    return {Workload::Steady, Workload::FlashSale, Workload::Crawler, Workload::Browsing};
}

Key product_key(std::uint64_t product_id) noexcept {
    return mix64(product_id + 0x5eed'0000'0000ULL);
}

std::vector<Key> generate_trace(const TraceSpec& spec) {
    if (spec.products == 0 || spec.requests == 0) {
        throw std::invalid_argument("trace needs products and requests");
    }
    Rng rng(spec.seed);
    const ZipfSampler zipf(spec.products, spec.zipf_exponent);
    // Rank -> product id permutation so that rank 0 is not product 0.
    const auto product_for_rank = [&](std::size_t rank) {
        return mix64(rank ^ spec.seed) % spec.products;
    };

    std::vector<Key> trace;
    trace.reserve(spec.requests);
    std::uint64_t crawler_cursor = 0;
    std::deque<Key> recent;
    const std::size_t phase_length =
        spec.requests / (spec.flash_phases == 0 ? 1 : spec.flash_phases) + 1;

    for (std::size_t i = 0; i < spec.requests; ++i) {
        Key key = product_key(product_for_rank(zipf.sample(rng)));
        switch (spec.workload) {
            case Workload::Steady:
                break;
            case Workload::FlashSale:
                if (rng.uniform() < spec.flash_share) {
                    const std::uint64_t phase = i / phase_length;
                    const std::uint64_t item = rng.below(spec.flash_items);
                    // Sale items are drawn from the long tail, a new set every phase.
                    key = product_key(mix64(phase * 1'000'003ULL + item) % spec.products);
                }
                break;
            case Workload::Crawler:
                if (rng.uniform() < spec.crawler_share) {
                    key = product_key(crawler_cursor);
                    crawler_cursor = (crawler_cursor + 1) % spec.products;
                }
                break;
            case Workload::Browsing:
                if (!recent.empty() && rng.uniform() < spec.revisit_share) {
                    key = recent[static_cast<std::size_t>(rng.below(recent.size()))];
                } else {
                    recent.push_front(key);
                    if (recent.size() > spec.revisit_depth) {
                        recent.pop_back();
                    }
                }
                break;
        }
        trace.push_back(key);
    }
    return trace;
}

}  // namespace pcc
