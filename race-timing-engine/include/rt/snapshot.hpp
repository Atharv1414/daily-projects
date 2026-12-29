#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>
#include <span>
#include <string>
#include <unordered_map>
#include <vector>

#include "rt/clock.hpp"
#include "rt/model.hpp"

namespace rt {

[[nodiscard]] std::uint32_t crc32(std::span<const std::byte> bytes, std::uint32_t seed = 0);

/// Everything needed to rebuild a race's results without the mats: the raw reads as they
/// arrived, the sync pulses, the entrants and the course.
///
/// A timing company keeps this because results get challenged weeks later, and because a truck
/// loses power. The raw reads are kept, not the results: re-running the engine over them proves
/// a result rather than restating it, and a fix to the engine can be applied to a past race.
struct RaceArchive {
    Course course;
    std::vector<Entrant> entrants;
    std::vector<TagRead> reads;
    std::unordered_map<MatId, std::vector<SyncSample>> syncs;
};

/// Writes to a temporary file and renames it into place, so a crash never leaves a half-written
/// archive where a good one was.
void save_archive(const std::filesystem::path& path, const RaceArchive& archive);

/// Returns nothing if the file is missing, truncated, the wrong version, or fails its checksum.
/// Every length read from the file is checked against what is left, so a corrupted archive
/// cannot make the loader allocate wildly or read past the end.
[[nodiscard]] std::optional<RaceArchive> load_archive(const std::filesystem::path& path,
                                                      std::string* error = nullptr);

}  // namespace rt
