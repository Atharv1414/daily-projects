#include "bmm/royalty.hpp"

#include <algorithm>
#include <cmath>
#include <map>

namespace bmm {

std::vector<Usage> merge_usage(std::span<const Usage> usage) {
    std::map<std::uint32_t, Usage> by_track;
    for (const Usage& u : usage) {
        Usage& total = by_track[u.track];
        total.track = u.track;
        total.plays += u.plays;
        total.seconds += u.seconds;
    }
    std::vector<Usage> merged;
    merged.reserve(by_track.size());
    for (const auto& [track, total] : by_track) merged.push_back(total);
    return merged;
}

std::vector<Usage> usage_from_log(std::span<const Play> log) {
    std::vector<Usage> usage;
    for (const Play& p : log) usage.push_back({p.track, 1, p.seconds()});
    return merge_usage(usage);
}

std::vector<Usage> usage_from_truth(std::span<const TruePlay> truth) {
    std::vector<Usage> usage;
    for (const TruePlay& t : truth) {
        if (t.track) usage.push_back({*t.track, 1, t.end - t.start});
    }
    return merge_usage(usage);
}

std::vector<Payment> share_fee(std::int64_t fee_pence, std::span<const Usage> usage) {
    // Work in whole milliseconds so that the split is exact integer arithmetic.
    std::vector<std::int64_t> weight;
    std::int64_t total = 0;
    for (const Usage& u : usage) {
        weight.push_back(std::max<std::int64_t>(0, std::llround(u.seconds * 1000.0)));
        total += weight.back();
    }
    if (total == 0 || fee_pence <= 0) return {};
    struct Share {
        Payment payment;
        std::int64_t remainder;
    };
    std::vector<Share> shares;
    std::int64_t paid = 0;
    for (std::size_t i = 0; i < usage.size(); ++i) {
        // fee = q * total + r keeps every product below total squared, so nothing overflows for
        // any realistic number of broadcast hours.
        const std::int64_t scaled = (fee_pence % total) * weight[i];
        const std::int64_t pence = (fee_pence / total) * weight[i] + scaled / total;
        shares.push_back({{usage[i], pence}, scaled % total});
        paid += pence;
    }
    std::ranges::sort(shares, [](const Share& a, const Share& b) {
        return a.remainder != b.remainder ? a.remainder > b.remainder
                                          : a.payment.usage.track < b.payment.usage.track;
    });
    for (std::size_t i = 0; paid < fee_pence; ++i, ++paid) ++shares[i].payment.pence;
    std::vector<Payment> payments;
    payments.reserve(shares.size());
    for (const Share& s : shares) payments.push_back(s.payment);
    std::ranges::sort(payments, [](const Payment& a, const Payment& b) {
        return a.pence != b.pence ? a.pence > b.pence : a.usage.track < b.usage.track;
    });
    return payments;
}

std::int64_t misallocated(std::span<const Payment> paid, std::span<const Payment> correct) {
    std::map<std::uint32_t, std::int64_t> difference;
    for (const Payment& p : paid) difference[p.usage.track] += p.pence;
    for (const Payment& p : correct) difference[p.usage.track] -= p.pence;
    std::int64_t over = 0;
    for (const auto& [track, pence] : difference) over += std::max<std::int64_t>(0, pence);
    return over;
}

}  // namespace bmm
