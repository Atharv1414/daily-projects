#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

#include "sbr/date.hpp"

namespace sbr {

/// The par fixed rate of a SONIA overnight indexed swap (OIS) of one maturity.
struct OisQuote {
    Tenor tenor;
    double rate = 0.0;
};

/// Growth of one pound rolled at SONIA each business day, like the Bank of England's SONIA
/// Compounded Index. Needed for swaps that are part-way through a coupon.
class SoniaIndex {
  public:
    SoniaIndex() = default;
    /// `rates[i]` is the fixing for the i-th London business day from `first`.
    SoniaIndex(Date first, const std::vector<double>& rates);

    /// The day after the last fixing's interest is earned: the index is known up to here.
    [[nodiscard]] Date known_to() const;
    [[nodiscard]] Date first() const { return first_; }
    /// Growth factor between two dates. Throws InputError if a fixing is missing.
    [[nodiscard]] double growth(Date from, Date to) const;
    /// The same history with one more day of interest at `rate`.
    [[nodiscard]] SoniaIndex extended(double rate) const;

  private:
    void append(double rate);
    [[nodiscard]] double level(Date d) const;

    Date first_;
    std::vector<double> daily_;  // index level for every calendar day from first_
};

/// Swaption volatilities in the Bachelier (normal) model on an expiry by swap-length grid.
class VolGrid {
  public:
    VolGrid() = default;
    VolGrid(std::vector<double> expiries, std::vector<double> lengths, std::vector<double> vols);

    struct Corner {
        std::size_t node = 0;
        double weight = 0.0;
    };
    /// Bilinear weights on the four surrounding nodes, flat beyond the edges.
    [[nodiscard]] std::array<Corner, 4> corners(double expiry, double length) const;

    [[nodiscard]] std::size_t size() const { return vols_.size(); }
    [[nodiscard]] const std::vector<double>& expiries() const { return expiries_; }
    [[nodiscard]] const std::vector<double>& lengths() const { return lengths_; }
    [[nodiscard]] const std::vector<double>& vols() const { return vols_; }
    void set(std::size_t node, double vol) { vols_.at(node) = vol; }

  private:
    std::vector<double> expiries_;
    std::vector<double> lengths_;
    std::vector<double> vols_;  // row per expiry, absolute (0.0080 = 80bp a year)
};

/// Everything needed to value a trade on one day.
struct Market {
    Date today;
    std::vector<OisQuote> quotes;
    VolGrid vols;
    SoniaIndex sonia;
};

/// An invented but realistic sterling market for `today`. Not real quotes.
[[nodiscard]] Market sample_market(Date today);

/// One day's move, in decimals (0.0001 = 1bp).
struct MarketMove {
    std::vector<double> quotes;
    std::vector<double> vols;
};

/// Seeded daily moves: level, slope and curvature with fat tails, small independent noise on each
/// quote, and vols that rise on days of large moves.
[[nodiscard]] std::vector<MarketMove> sample_history(const Market& market, std::size_t days,
                                                     std::uint64_t seed);

/// The market after a move, on the same day. Vols are floored at 1bp.
[[nodiscard]] Market shifted(const Market& market, const MarketMove& move);

}  // namespace sbr
