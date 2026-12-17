#pragma once

#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace cat {

enum class Peril : std::uint8_t { River, SurfaceWater, Coastal };
inline constexpr std::size_t kPerilCount = 3;
[[nodiscard]] std::string_view to_string(Peril p) noexcept;

/// A rectangular grid of 500 m cells. Cells carry what the hazard model needs to turn a
/// water level into a depth: how far above the nearest river or sea they sit, which river
/// reach drains them, and the standard of any flood defence.
struct Grid {
    std::uint32_t width = 0;
    std::uint32_t height = 0;
    std::vector<float> ground_above_water_m;  ///< ground level above normal river/sea level
    std::vector<std::uint16_t> reach;         ///< river reach id, or kNoReach
    std::vector<float> defence_rp;            ///< defended up to this return period (0 = none)
    std::vector<std::uint8_t> coastal;        ///< 1 if the sea can reach the cell

    static constexpr std::uint16_t kNoReach = UINT16_MAX;

    [[nodiscard]] std::uint32_t cell_count() const noexcept { return width * height; }
    [[nodiscard]] std::uint32_t cell(std::uint32_t x, std::uint32_t y) const noexcept {
        return y * width + x;
    }
};

struct FootprintCell {
    std::uint32_t cell = 0;
    float depth_m = 0.0F;  ///< water depth above ground in this cell
};

/// One stochastic flood: how often it happens and which cells it wets.
struct Event {
    std::uint32_t id = 0;
    Peril peril = Peril::River;
    std::uint16_t source = 0;    ///< reach, town or coast segment that floods
    double return_period = 0.0;  ///< severity, as the return period of the water level
    double annual_rate = 0.0;    ///< expected occurrences per year
    std::uint32_t footprint_begin = 0;
    std::uint32_t footprint_end = 0;
};

/// The catalogue owns every footprint in one flat array (cache-friendly, one allocation).
class EventCatalogue {
  public:
    std::uint32_t add(Event event, std::span<const FootprintCell> footprint);

    [[nodiscard]] std::span<const Event> events() const noexcept { return events_; }
    [[nodiscard]] std::span<const FootprintCell> footprint(const Event& e) const noexcept;
    [[nodiscard]] double total_rate() const noexcept;
    [[nodiscard]] std::size_t footprint_cells() const noexcept { return cells_.size(); }

  private:
    std::vector<Event> events_;
    std::vector<FootprintCell> cells_;
};

/// Turns a set of event severities on one source into occurrence rates, so that the rate
/// of events at least as severe as T is exactly 1/T: rate_i = 1/T_i − 1/T_{i+1}.
/// `return_periods` must be strictly increasing and positive.
[[nodiscard]] std::vector<double> rates_from_return_periods(std::span<const double> return_periods);

/// River or sea level reached by an event of return period T (Gumbel-style: linear in ln T).
[[nodiscard]] double water_level_m(Peril peril, double return_period) noexcept;

/// Depth in a cell for an event. Defences hold below their standard, then overtop fully.
[[nodiscard]] double cell_depth_m(const Grid& grid, std::uint32_t cell, Peril peril,
                                  double return_period) noexcept;

}  // namespace cat
