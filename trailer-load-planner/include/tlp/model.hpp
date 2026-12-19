// Domain model: consignment items, trailer specifications and the axle-load model.
#pragma once

#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "tlp/core.hpp"

namespace tlp {

/// One physical unit to load (a manifest line with qty 3 becomes three Items).
struct Item {
    std::string id;
    std::string sku;
    std::string description;
    Dims dims;
    double weight_kg{0.0};
    double max_top_load_kg{0.0};  // weight it can carry on top; 0 = nothing may be stacked on it
    bool fragile{false};          // nothing may rest on it, whatever max_top_load says
    bool upright{false};          // "this way up": may only rotate about the vertical axis
    int drop{1};                  // delivery stop; drop 1 is unloaded first, from the rear doors
};

struct AxleLimits {
    double steer_kg{8000.0};
    double drive_kg{19000.0};  // tractor rear group: drive axle + mid-lift
    double trailer_group_kg{24000.0};
    double gross_kg{44000.0};
};

/// A tractor + semi-trailer. x = 0 is the trailer headboard (nose); the doors are at x = length.
struct TrailerSpec {
    std::string name;
    std::string description;
    Dims internal;
    double max_payload_kg{0.0};
    Mm kingpin_x{0};                   // kingpin position measured from the headboard
    Mm bogie_x{0};                     // centre of the trailer's axle group
    double trailer_tare_kg{0.0};       // empty trailer weight
    Mm trailer_tare_com_x{0};          // where that weight acts
    double steer_tare_kg{0.0};         // empty tractor, steer axle
    double drive_tare_kg{0.0};         // empty tractor, drive axle
    Mm tractor_wheelbase{0};           // steer axle to drive axle
    Mm fifth_wheel_ahead_of_drive{0};  // fifth-wheel (kingpin) position ahead of the drive axle
    AxleLimits limits;
};

/// The 13.6 m curtain-sider on a 6-axle, 44-tonne UK artic (the workhorse of UK general haulage).
[[nodiscard]] TrailerSpec curtainsider();
/// A 13.4 m refrigerated trailer: heavier tare, less internal height, so lower payload.
[[nodiscard]] TrailerSpec reefer();
[[nodiscard]] std::optional<TrailerSpec> trailer_by_name(std::string_view name);

struct AxleLoads {
    double steer_kg{0.0};
    double drive_kg{0.0};
    double trailer_group_kg{0.0};
    double gross_kg{0.0};
    double kingpin_kg{0.0};
    double cargo_kg{0.0};
    double cargo_com_x{0.0};  // cargo centre of mass from the headboard, mm

    /// Highest load / limit ratio over the four limits (1.0 = exactly at a limit).
    [[nodiscard]] double max_utilisation(const AxleLimits& limits) const noexcept;
    [[nodiscard]] bool within(const AxleLimits& limits) const noexcept;
};

/// Statics of a semi-trailer as a beam on two supports (kingpin and axle group), with the
/// kingpin reaction shared between the tractor axles by lever arm about the fifth wheel.
/// cargo_moment is sum(weight_kg * centre_x_mm) over every placed item.
[[nodiscard]] AxleLoads compute_axle_loads(const TrailerSpec& trailer, double cargo_kg,
                                           double cargo_moment);

struct ShiftChoice {
    Mm shift{0};
    AxleLoads loads;
};

/// Sliding the whole load towards the doors moves weight from the tractor to the trailer
/// axles. Picks the shift in [0, max_shift] (10 mm steps) that minimises the worst axle ratio.
[[nodiscard]] ShiftChoice best_shift(const TrailerSpec& trailer, double cargo_kg,
                                     double cargo_moment, Mm max_shift);

}  // namespace tlp
