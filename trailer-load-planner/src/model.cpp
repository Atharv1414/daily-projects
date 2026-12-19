#include "tlp/model.hpp"

#include <algorithm>
#include <array>

namespace tlp {

namespace {

constexpr std::array kUpright{Orientation::kLWH, Orientation::kWLH};
constexpr std::array kAny{Orientation::kLWH, Orientation::kWLH, Orientation::kLHW,
                          Orientation::kHLW, Orientation::kWHL, Orientation::kHWL};

}  // namespace

std::span<const Orientation> orientations(bool upright) noexcept {
    if (upright) {
        return {kUpright.data(), kUpright.size()};
    }
    return {kAny.data(), kAny.size()};
}

std::string_view to_string(Orientation o) noexcept {
    switch (o) {
        case Orientation::kLWH:
            return "LWH";
        case Orientation::kWLH:
            return "WLH";
        case Orientation::kLHW:
            return "LHW";
        case Orientation::kHLW:
            return "HLW";
        case Orientation::kWHL:
            return "WHL";
        case Orientation::kHWL:
            return "HWL";
    }
    return "?";
}

TrailerSpec curtainsider() {
    TrailerSpec t;
    t.name = "curtainsider";
    t.description = "13.6 m tri-axle curtain-sider, 6x2 tractor, 44 t gross";
    t.internal = {13600, 2480, 2700};
    t.max_payload_kg = 29000.0;
    t.kingpin_x = 1200;
    t.bogie_x = 9800;
    t.trailer_tare_kg = 7000.0;
    t.trailer_tare_com_x = 7200;
    t.steer_tare_kg = 5000.0;
    t.drive_tare_kg = 3600.0;
    t.tractor_wheelbase = 3800;
    t.fifth_wheel_ahead_of_drive = 700;
    t.limits = {8000.0, 19000.0, 24000.0, 44000.0};
    return t;
}

TrailerSpec reefer() {
    TrailerSpec t;
    t.name = "reefer";
    t.description = "13.4 m refrigerated tri-axle, nose-mounted fridge unit, 44 t gross";
    t.internal = {13400, 2460, 2500};
    t.max_payload_kg = 27000.0;
    t.kingpin_x = 1300;
    t.bogie_x = 9700;
    t.trailer_tare_kg = 8600.0;
    t.trailer_tare_com_x = 6400;
    t.steer_tare_kg = 5000.0;
    t.drive_tare_kg = 3600.0;
    t.tractor_wheelbase = 3800;
    t.fifth_wheel_ahead_of_drive = 700;
    t.limits = {8000.0, 19000.0, 24000.0, 44000.0};
    return t;
}

std::optional<TrailerSpec> trailer_by_name(std::string_view name) {
    if (name == "curtainsider") {
        return curtainsider();
    }
    if (name == "reefer") {
        return reefer();
    }
    return std::nullopt;
}

double AxleLoads::max_utilisation(const AxleLimits& limits) const noexcept {
    return std::max({steer_kg / limits.steer_kg, drive_kg / limits.drive_kg,
                     trailer_group_kg / limits.trailer_group_kg, gross_kg / limits.gross_kg});
}

bool AxleLoads::within(const AxleLimits& limits) const noexcept {
    return kingpin_kg >= 0.0 && max_utilisation(limits) <= 1.0 + 1e-9;
}

AxleLoads compute_axle_loads(const TrailerSpec& trailer, double cargo_kg, double cargo_moment) {
    AxleLoads out;
    out.cargo_kg = cargo_kg;
    out.cargo_com_x = cargo_kg > 0.0 ? cargo_moment / cargo_kg : 0.0;

    const auto kingpin = static_cast<double>(trailer.kingpin_x);
    const auto span = static_cast<double>(trailer.bogie_x - trailer.kingpin_x);
    const double total = cargo_kg + trailer.trailer_tare_kg;
    // Moments about the kingpin: the trailer axle group carries moment / span.
    const double moment =
        (cargo_moment - cargo_kg * kingpin) +
        trailer.trailer_tare_kg * (static_cast<double>(trailer.trailer_tare_com_x) - kingpin);
    out.trailer_group_kg = moment / span;
    out.kingpin_kg = total - out.trailer_group_kg;

    // The kingpin load sits on the fifth wheel, a little ahead of the drive axle.
    const double steer_share = static_cast<double>(trailer.fifth_wheel_ahead_of_drive) /
                               static_cast<double>(trailer.tractor_wheelbase);
    out.steer_kg = trailer.steer_tare_kg + out.kingpin_kg * steer_share;
    out.drive_kg = trailer.drive_tare_kg + out.kingpin_kg * (1.0 - steer_share);
    out.gross_kg = out.steer_kg + out.drive_kg + out.trailer_group_kg;
    return out;
}

ShiftChoice best_shift(const TrailerSpec& trailer, double cargo_kg, double cargo_moment,
                       Mm max_shift) {
    ShiftChoice best{0, compute_axle_loads(trailer, cargo_kg, cargo_moment)};
    double best_util = best.loads.max_utilisation(trailer.limits);
    constexpr Mm kStep = 10;
    for (Mm s = kStep; s <= max_shift + kStep - 1; s += kStep) {
        const Mm shift = std::min(s, max_shift);
        const AxleLoads loads = compute_axle_loads(
            trailer, cargo_kg, cargo_moment + cargo_kg * static_cast<double>(shift));
        const double util = loads.max_utilisation(trailer.limits);
        if (loads.kingpin_kg >= 0.0 && util < best_util - 1e-12) {
            best = {shift, loads};
            best_util = util;
        }
    }
    return best;
}

}  // namespace tlp
