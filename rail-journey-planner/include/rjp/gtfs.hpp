#pragma once

#include <filesystem>
#include <string>
#include <string_view>
#include <vector>

#include "rjp/network.hpp"

namespace rjp {

/// Splits one CSV record (RFC 4180 quoting, no embedded newlines).
[[nodiscard]] Result<std::vector<std::string>> split_csv_line(std::string_view line);

/// Loads a GTFS-style feed folder: stops.txt, trips.txt, stop_times.txt and an optional
/// transfers.txt. Columns are found by header name, so order does not matter. In
/// transfers.txt a row with from_stop_id == to_stop_id sets that station's minimum
/// connection time; any other row is a footpath. Errors name the file and line.
[[nodiscard]] Result<Network> load_gtfs(const std::filesystem::path& dir);

/// Writes a feed that load_gtfs reads back to an identical network.
void write_gtfs(const Network& net, const std::filesystem::path& dir);

/// "HH:MM:SS" with hours past 23 allowed, as GTFS expects.
[[nodiscard]] std::string gtfs_time(Time t);

}  // namespace rjp
