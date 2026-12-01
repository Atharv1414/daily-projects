#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <variant>

#include "pcc/sharded_cache.hpp"

namespace pcc {

/// A small line-based text protocol, in the spirit of memcached and Redis inline commands:
///
///   GET <key>
///   SET <key> <value...>           value is the rest of the line
///   SETEX <key> <ttl-ms> <value...>
///   DEL <key>
///   TTL <key>
///   STATS
///   QUIT
namespace command {
struct Get {
    std::string key;
};
struct Set {
    std::string key;
    std::string value;
    std::optional<std::uint64_t> ttl_ms;
};
struct Del {
    std::string key;
};
struct Ttl {
    std::string key;
};
struct Stats {};
struct Quit {};
}  // namespace command

using Command = std::variant<command::Get, command::Set, command::Del, command::Ttl, command::Stats,
                             command::Quit>;

struct ParseResult {
    std::optional<Command> command;
    std::string error;  ///< set when command is empty

    [[nodiscard]] bool ok() const noexcept { return command.has_value(); }
};

[[nodiscard]] ParseResult parse_command(std::string_view line);

/// Executes a command and renders the reply line(s): `+OK`, `$<value>`, `(nil)`, `:<int>` or
/// `-ERR <reason>`.
[[nodiscard]] std::string execute(ShardedCache& cache, const Command& command);

/// Formats cache statistics as `name value` lines.
[[nodiscard]] std::string format_stats(const CacheStats& stats);

}  // namespace pcc
