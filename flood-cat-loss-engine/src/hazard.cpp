#include "cat/hazard.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace cat {

std::string_view to_string(Peril p) noexcept {
    switch (p) {
        case Peril::River:
            return "river";
        case Peril::SurfaceWater:
            return "surface water";
        case Peril::Coastal:
            return "coastal";
    }
    return "unknown";
}

std::uint32_t EventCatalogue::add(Event event, std::span<const FootprintCell> footprint) {
    if (!(event.annual_rate >= 0.0) || !std::isfinite(event.annual_rate)) {
        throw std::invalid_argument("event rate must be finite and non-negative");
    }
    event.id = static_cast<std::uint32_t>(events_.size());
    event.footprint_begin = static_cast<std::uint32_t>(cells_.size());
    cells_.insert(cells_.end(), footprint.begin(), footprint.end());
    event.footprint_end = static_cast<std::uint32_t>(cells_.size());
    events_.push_back(event);
    return event.id;
}

std::span<const FootprintCell> EventCatalogue::footprint(const Event& e) const noexcept {
    return std::span<const FootprintCell>(cells_).subspan(e.footprint_begin,
                                                          e.footprint_end - e.footprint_begin);
}

double EventCatalogue::total_rate() const noexcept {
    double total = 0.0;
    for (const auto& e : events_) total += e.annual_rate;
    return total;
}

std::vector<double> rates_from_return_periods(std::span<const double> return_periods) {
    std::vector<double> rates(return_periods.size());
    for (std::size_t i = 0; i < return_periods.size(); ++i) {
        const double t = return_periods[i];
        if (!(t > 0.0)) throw std::invalid_argument("return periods must be positive");
        if (i + 1 < return_periods.size() && !(return_periods[i + 1] > t)) {
            throw std::invalid_argument("return periods must be strictly increasing");
        }
        const double next = i + 1 < return_periods.size() ? 1.0 / return_periods[i + 1] : 0.0;
        rates[i] = 1.0 / t - next;
    }
    return rates;
}

double water_level_m(Peril peril, double return_period) noexcept {
    const double lnt = std::log(std::max(return_period, 1.0));
    switch (peril) {
        // Above bankfull, which a river reaches about every other year.
        case Peril::River:
            return 0.62 * (lnt - std::log(2.0));  // 1-in-100: 2.4 m
        case Peril::Coastal:
            return 0.40 + 0.55 * lnt;  // surge on a high tide
        case Peril::SurfaceWater:
            return 0.07 * (lnt - std::log(5.0));  // ponding, shallow
    }
    return 0.0;
}

double cell_depth_m(const Grid& grid, std::uint32_t cell, Peril peril,
                    double return_period) noexcept {
    const double defence = grid.defence_rp[cell];
    // Surface water comes from rain falling behind the defences, so they don't stop it.
    if (peril == Peril::SurfaceWater) return water_level_m(peril, return_period);
    const double level = water_level_m(peril, return_period);
    const double depth = level - static_cast<double>(grid.ground_above_water_m[cell]);
    if (defence <= 0.0) return depth;
    if (return_period < defence) return 0.0;
    // Overtopped: only the water above the crest spills over, so the depth behind the wall
    // grows with the excess over the design level rather than jumping to the open-floodplain
    // depth (and a little extra for the breach risk once a wall is overtopped).
    const double excess = level - water_level_m(peril, defence);
    return std::min(depth, 0.15 + 1.5 * excess);
}

}  // namespace cat
