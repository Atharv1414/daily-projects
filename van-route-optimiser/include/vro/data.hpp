#pragma once

// Synthetic delivery days, CSV files in and out, and human-readable reports.

#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include "vro/solution.hpp"

namespace vro {

struct GeneratorConfig {
    int customers = 400;
    std::uint64_t seed = 7;
    Fleet fleet{};
};

struct DeliveryDay {
    Stop depot;
    std::vector<Stop> customers;
};

/// A parcel depot near Daventry serving Northamptonshire, south Leicestershire, north
/// Oxfordshire and Warwickshire. Homes and businesses cluster around 11 towns with rural drops
/// in between; windows are all-day, morning, afternoon, one-hour premium slots or business hours.
[[nodiscard]] DeliveryDay generate_day(const GeneratorConfig& config);

/// Columns: kind,id,town,lat,lon,parcels,ready,due,service_s. The first data row is the depot.
void write_stops_csv(const std::filesystem::path& path, const DeliveryDay& day);
/// Reads stops back with file:line error messages for every bad row.
[[nodiscard]] Result<DeliveryDay> read_stops_csv(const std::filesystem::path& path);

/// One row per stop: van,seq,stop_id,town,arrive,start,leave,parcels_left.
void write_routes_csv(const std::filesystem::path& path, const Instance& inst, const Solution& sol);
/// Reads a plan written by write_routes_csv (only van, seq and stop_id are used), so plans from
/// elsewhere can be checked with `vro check`.
[[nodiscard]] Result<Solution> read_routes_csv(const std::filesystem::path& path,
                                               const Instance& inst);

[[nodiscard]] std::string kpi_summary(const Instance& inst, const Solution& sol);
/// Driver's sheet for one van: stop, window, arrival, wait and load at every stop.
[[nodiscard]] std::string van_manifest(const Instance& inst, const Solution& sol, std::size_t van);
/// A map of every route, coloured by van, with the depot and any missed customers marked.
[[nodiscard]] std::string render_svg(const Instance& inst, const Solution& sol,
                                     const std::string& title);

}  // namespace vro
