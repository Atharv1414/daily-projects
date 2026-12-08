#include "vro/instance.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>
#include <set>
#include <sstream>

namespace vro {

double haversine_km(Location a, Location b) {
    constexpr double kEarthKm = 6371.0088;
    constexpr double kRad = std::numbers::pi / 180.0;
    const double dlat = (b.lat - a.lat) * kRad;
    const double dlon = (b.lon - a.lon) * kRad;
    const double h =
        std::sin(dlat / 2) * std::sin(dlat / 2) +
        std::cos(a.lat * kRad) * std::cos(b.lat * kRad) * std::sin(dlon / 2) * std::sin(dlon / 2);
    return 2.0 * kEarthKm * std::asin(std::min(1.0, std::sqrt(h)));
}

namespace {

void validate(const Stop& depot, const std::vector<Stop>& customers, const Fleet& fleet,
              std::vector<std::string>& errors) {
    if (fleet.vans < 1) errors.push_back("fleet needs at least one van");
    if (fleet.capacity < 1) errors.push_back("van capacity must be positive");
    if (fleet.shift_end <= fleet.shift_start) errors.push_back("shift must end after it starts");
    if (fleet.van_day < 0 || fleet.per_km < 0 || fleet.driver_per_hour < 0) {
        errors.push_back("costs must not be negative");
    }
    if (depot.demand != 0) errors.push_back("depot demand must be 0");
    std::set<std::string> ids{depot.id};
    for (const auto& c : customers) {
        const std::string who = "customer " + c.id;
        if (c.id.empty()) errors.push_back("customer with an empty id");
        if (!ids.insert(c.id).second) errors.push_back("duplicate id " + c.id);
        if (c.demand <= 0) errors.push_back(who + ": demand must be positive");
        if (c.demand > fleet.capacity) errors.push_back(who + ": demand exceeds van capacity");
        if (c.ready > c.due) errors.push_back(who + ": window opens after it closes");
        if (c.due < fleet.shift_start || c.ready > fleet.shift_end) {
            errors.push_back(who + ": window is outside the shift");
        }
        if (c.service < 0) errors.push_back(who + ": negative service time");
        if (std::abs(c.loc.lat) > 90.0 || std::abs(c.loc.lon) > 180.0) {
            errors.push_back(who + ": coordinates out of range");
        }
    }
}

}  // namespace

Result<Instance> Instance::create(Stop depot, std::vector<Stop> customers, Fleet fleet,
                                  TravelModel model, int neighbour_count) {
    const std::size_t n = customers.size() + 1;
    std::vector<Location> locs;
    locs.reserve(n);
    locs.push_back(depot.loc);
    for (const auto& c : customers) locs.push_back(c.loc);

    std::vector<std::int64_t> metres(n * n, 0);
    std::vector<Seconds> travel(n * n, 0);
    for (std::size_t i = 0; i < n; ++i) {
        for (std::size_t j = 0; j < n; ++j) {
            if (i == j) continue;
            const double km = haversine_km(locs[i], locs[j]) * model.circuity;
            const double urban = std::min(km, model.urban_km);
            const double rural = km - urban;
            const double secs = urban / model.urban_kmh * 3600.0 + rural / model.rural_kmh * 3600.0;
            metres[i * n + j] = std::llround(km * 1000.0);
            travel[i * n + j] =
                static_cast<Seconds>(std::lround(secs)) + (j == 0 ? 0 : model.parking);
        }
    }
    return build(std::move(depot), std::move(customers), fleet, std::move(metres),
                 std::move(travel), neighbour_count);
}

Result<Instance> Instance::from_matrices(Stop depot, std::vector<Stop> customers, Fleet fleet,
                                         std::vector<std::int64_t> metres,
                                         std::vector<Seconds> travel, int neighbour_count) {
    const std::size_t n = customers.size() + 1;
    if (metres.size() != n * n || travel.size() != n * n) {
        return Error{"matrices must have (customers + 1)^2 entries"};
    }
    for (std::size_t i = 0; i < n * n; ++i) {
        if (metres[i] < 0 || travel[i] < 0) return Error{"matrices must not be negative"};
    }
    return build(std::move(depot), std::move(customers), fleet, std::move(metres),
                 std::move(travel), neighbour_count);
}

Result<Instance> Instance::build(Stop depot, std::vector<Stop> customers, Fleet fleet,
                                 std::vector<std::int64_t> metres, std::vector<Seconds> travel,
                                 int neighbour_count) {
    std::vector<std::string> errors;
    validate(depot, customers, fleet, errors);
    if (!errors.empty()) {
        std::ostringstream out;
        for (std::size_t i = 0; i < errors.size(); ++i) out << (i ? "; " : "") << errors[i];
        return Error{out.str()};
    }

    Instance inst;
    depot.demand = 0;
    depot.service = 0;
    depot.ready = fleet.shift_start;
    depot.due = fleet.shift_end;
    inst.stops_.reserve(customers.size() + 1);
    inst.stops_.push_back(std::move(depot));
    for (auto& c : customers) inst.stops_.push_back(std::move(c));
    inst.fleet_ = fleet;
    inst.metres_ = std::move(metres);
    inst.travel_ = std::move(travel);

    const std::size_t n = inst.stops_.size();
    inst.arc_.assign(n * n, 0);
    for (std::size_t c = 0; c < n * n; ++c) {
        // Rounded to the nearest penny per leg: costs stay integers, sums stay exact.
        const Pence distance = (inst.metres_[c] * fleet.per_km + 500) / 1000;
        const Pence time =
            (static_cast<Pence>(inst.travel_[c]) * fleet.driver_per_hour + 1800) / 3600;
        inst.arc_[c] = distance + time;
    }

    // Granular neighbourhoods: local search only tries moves that create an edge to one of a
    // customer's k nearest customers. Long edges almost never appear in good solutions.
    const int customers_count = static_cast<int>(n) - 1;
    inst.k_ = std::max(0, std::min(neighbour_count, customers_count - 1));
    inst.neighbours_.assign(n * idx(inst.k_), 0);
    std::vector<int> order(n > 0 ? n - 1 : 0);
    for (int i = 1; i < static_cast<int>(n); ++i) {
        std::iota(order.begin(), order.end(), 1);
        std::erase(order, i);
        std::partial_sort(order.begin(), order.begin() + inst.k_, order.end(), [&](int a, int b) {
            const auto da = inst.metres(i, a);
            const auto db = inst.metres(i, b);
            return da != db ? da < db : a < b;
        });
        std::copy_n(order.begin(), inst.k_,
                    inst.neighbours_.begin() + static_cast<std::ptrdiff_t>(idx(i) * idx(inst.k_)));
        order.resize(n - 1);
    }
    return inst;
}

std::span<const int> Instance::neighbours(int node) const {
    return {neighbours_.data() + idx(node) * idx(k_), idx(k_)};
}

int Instance::total_demand() const {
    int total = 0;
    for (const auto& s : stops_) total += s.demand;
    return total;
}

int Instance::min_vans_by_capacity() const {
    return (total_demand() + fleet_.capacity - 1) / fleet_.capacity;
}

Pence Instance::service_cost(int node) const {
    return (static_cast<Pence>(stop(node).service) * fleet_.driver_per_hour + 1800) / 3600;
}

}  // namespace vro
