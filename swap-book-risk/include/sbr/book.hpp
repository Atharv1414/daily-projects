#pragma once

#include <cstdint>
#include <filesystem>
#include <iosfwd>
#include <span>
#include <string>
#include <vector>

#include "sbr/date.hpp"

namespace sbr {

enum class Kind : std::uint8_t { Swap, Swaption };
enum class Side : std::uint8_t { Pay, Receive };  ///< whether we pay or receive the fixed rate

/// A SONIA swap, or an option to enter one.
struct Trade {
    std::string id;
    Kind kind = Kind::Swap;
    Side side = Side::Pay;
    bool sold = false;  ///< swaptions only: we wrote the option
    double notional = 0.0;
    double rate = 0.0;  ///< fixed rate or strike
    Date start{};
    Date end{};
    double amortisation = 0.0;  ///< share of the opening notional repaid after each period
    Date expiry{};              ///< swaptions only
};

/// One annual coupon, already on business days.
struct Coupon {
    Date start{};
    Date end{};
    double accrual = 0.0;
    double notional = 0.0;
};

/// What the pricing loop reads: flat, with no strings and no schedules to build.
struct CompiledTrade {
    Kind kind = Kind::Swap;
    double sign = 1.0;       ///< +1 pays fixed, -1 receives fixed
    double direction = 1.0;  ///< +1 bought option, -1 sold
    double rate = 0.0;
    Date expiry{};
    double length = 0.0;  ///< swap length in years, for the vol grid
    std::uint32_t first_coupon = 0;
    std::uint32_t coupons = 0;
};

class Book {
  public:
    /// Validates and compiles a trade. Throws InputError and leaves the book unchanged if it is
    /// bad.
    void add(Trade trade);

    [[nodiscard]] std::size_t size() const { return trades_.size(); }
    [[nodiscard]] const std::vector<Trade>& trades() const { return trades_; }
    [[nodiscard]] std::span<const CompiledTrade> compiled() const { return compiled_; }
    [[nodiscard]] std::span<const Coupon> coupons(const CompiledTrade& t) const {
        return std::span(coupons_).subspan(t.first_coupon, t.coupons);
    }
    [[nodiscard]] Date last_date() const { return last_date_; }

  private:
    std::vector<Trade> trades_;
    std::vector<CompiledTrade> compiled_;
    std::vector<Coupon> coupons_;
    Date last_date_;
};

void write_csv(const Book& book, std::ostream& out);
/// Reads a book. An InputError names the line at fault.
[[nodiscard]] Book read_csv(std::istream& in);
[[nodiscard]] Book load_book(const std::filesystem::path& path);

/// A seeded dealer's book: mostly swaps, some part-way through their life, one in seven a swaption.
[[nodiscard]] Book sample_book(Date today, std::size_t trades, std::uint64_t seed);

}  // namespace sbr
