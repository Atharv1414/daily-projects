#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace disclosure {

/// Seconds to add to UTC for UK clock time: 3600 in British Summer Time, otherwise 0.
[[nodiscard]] std::int64_t uk_offset(std::int64_t utc) noexcept;

/// "2026-03-04T10:22:00Z" to seconds since 1970. Rejects impossible dates.
[[nodiscard]] std::optional<std::int64_t> parse_iso(std::string_view text) noexcept;
[[nodiscard]] std::string format_iso(std::int64_t utc);

/// "4 March 2026 at 10:22" (the "at" is optional) read as a bare clock time with no zone.
[[nodiscard]] std::optional<std::int64_t> parse_clock(std::string_view text) noexcept;
[[nodiscard]] std::string format_clock(std::int64_t clock, bool with_at);

}  // namespace disclosure
