#pragma once

#include <cstdint>
#include <istream>
#include <ostream>
#include <string>
#include <string_view>
#include <vector>

#include "rte/route.hpp"

namespace rte {

/// One line of a BGP update feed, in a pipe-separated text format modelled
/// on `bgpdump -m` output:
///
///   TIME|A|PEER|PREFIX|NEXT_HOP|AS_PATH|LOCAL_PREF|MED|ORIGIN   announce
///   TIME|W|PEER|PREFIX                                          withdraw
///   TIME|DOWN|PEER  /  TIME|UP|PEER                             session state
///
/// AS_PATH is space separated; LOCAL_PREF 0 means "use the peer default";
/// ORIGIN is i, e or ?.
struct Event {
    enum class Kind : std::uint8_t { Announce, Withdraw, PeerDown, PeerUp };
    double time = 0.0;
    Kind kind = Kind::Announce;
    PeerId peer = 0;
    Prefix prefix;
    PathAttributes attrs;
};

Result<Event> parse_event(std::string_view line);
std::string format_event(const Event& event);

struct ParseReport {
    std::vector<Event> events;
    std::size_t lines = 0;
    std::size_t skipped = 0;          ///< blank lines and '#' comments
    std::vector<std::string> errors;  ///< "line N: reason", capped at 20
    std::size_t error_count = 0;
};

/// Reads a whole feed. Bad lines are reported and skipped, not fatal:
/// one corrupt line in a 200k-line feed must not stop the router.
ParseReport read_events(std::istream& in);
void write_events(std::ostream& out, const std::vector<Event>& events);

}  // namespace rte
