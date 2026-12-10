#pragma once

#include <cstdint>
#include <span>
#include <vector>

#include "bmm/broadcast.hpp"
#include "bmm/monitor.hpp"

namespace bmm {

struct Usage {
    std::uint32_t track = 0;
    std::uint32_t plays = 0;
    double seconds = 0;
};

struct Payment {
    Usage usage;
    std::int64_t pence = 0;
};

[[nodiscard]] std::vector<Usage> usage_from_log(std::span<const Play> log);
[[nodiscard]] std::vector<Usage> usage_from_truth(std::span<const TruePlay> truth);
/// Adds up several stations. Result is sorted by track.
[[nodiscard]] std::vector<Usage> merge_usage(std::span<const Usage> usage);

/// Splits a licence fee by seconds used. Largest-remainder rounding, so payments always add up to
/// the fee to the penny. Highest payment first.
[[nodiscard]] std::vector<Payment> share_fee(std::int64_t fee_pence, std::span<const Usage> usage);

/// Pence of the fee that went to a different recording than a perfect log would have paid.
[[nodiscard]] std::int64_t misallocated(std::span<const Payment> paid,
                                        std::span<const Payment> correct);

}  // namespace bmm
