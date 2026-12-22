#pragma once

#include <cstdint>
#include <filesystem>
#include <span>
#include <stdexcept>

#include "pvs/engine.hpp"

namespace pvs {

/// A snapshot that is missing, damaged, from another version or inconsistent.
class SnapshotError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

/// CRC-32 (the zlib polynomial).
[[nodiscard]] std::uint32_t crc32(std::span<const std::byte> bytes) noexcept;

/// Writes to a temporary file beside `path`, then renames it. A crash leaves the old snapshot.
void write_snapshot(const IndexState& state, const std::filesystem::path& path);

/// Reads and checks everything: header, section lengths, checksums, sizes and every graph link.
[[nodiscard]] IndexState read_snapshot(const std::filesystem::path& path);

}  // namespace pvs
