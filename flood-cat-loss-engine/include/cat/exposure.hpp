#pragma once

#include <cstdint>
#include <iosfwd>
#include <span>
#include <string_view>
#include <vector>

#include "cat/result.hpp"

namespace cat {

enum class Construction : std::uint8_t { Masonry, Timber, Modern, Steel };
enum class Occupancy : std::uint8_t { Residential, Commercial };

inline constexpr std::size_t kConstructionCount = 4;
inline constexpr std::size_t kOccupancyCount = 2;

[[nodiscard]] std::string_view to_string(Construction c) noexcept;
[[nodiscard]] std::string_view to_string(Occupancy o) noexcept;

/// One insured property: where it is, how it is built, and the policy on it.
struct Location {
    std::uint32_t id = 0;
    std::uint32_t cell = 0;  ///< grid cell (row-major) the property sits in
    Construction construction = Construction::Masonry;
    Occupancy occupancy = Occupancy::Residential;
    double buildings_si = 0.0;    ///< buildings sum insured, £
    double contents_si = 0.0;     ///< contents sum insured, £
    double floor_height_m = 0.0;  ///< ground floor above the surrounding ground, m
    double deductible = 0.0;      ///< policy excess per claim, £
    double limit = 0.0;           ///< most the policy pays per event, £
};

struct Portfolio {
    std::vector<Location> locations;

    [[nodiscard]] double total_sum_insured() const noexcept;
};

/// Checks one location's values. Returns an empty string when valid.
[[nodiscard]] std::string validate(const Location& location, std::uint32_t cell_count);

/// Reads a portfolio CSV (header line required). Every problem names its line number.
[[nodiscard]] Result<Portfolio> read_portfolio_csv(std::istream& in, std::uint32_t cell_count);
void write_portfolio_csv(std::ostream& out, std::span<const Location> locations);

/// Compressed index from grid cell to the locations inside it (CSR layout), so an event
/// footprint finds its properties without scanning the whole book.
class CellIndex {
  public:
    CellIndex() = default;
    CellIndex(std::span<const Location> locations, std::uint32_t cell_count);

    [[nodiscard]] std::span<const std::uint32_t> in_cell(std::uint32_t cell) const noexcept;
    [[nodiscard]] std::uint32_t cell_count() const noexcept {
        return offsets_.empty() ? 0U : static_cast<std::uint32_t>(offsets_.size() - 1);
    }

  private:
    std::vector<std::uint32_t> offsets_;
    std::vector<std::uint32_t> members_;
};

}  // namespace cat
