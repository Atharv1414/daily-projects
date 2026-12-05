#include "rjp/time.hpp"

#include <charconv>
#include <cstdio>

namespace rjp {
namespace {

std::optional<int> parse_int(std::string_view s) {
    if (s.empty() || s.size() > 3) {
        return std::nullopt;
    }
    int value = 0;
    const auto* end = s.data() + s.size();
    auto [ptr, ec] = std::from_chars(s.data(), end, value);
    if (ec != std::errc{} || ptr != end || value < 0) {
        return std::nullopt;
    }
    return value;
}

}  // namespace

std::optional<Time> parse_time(std::string_view text) {
    while (!text.empty() && text.front() == ' ') {
        text.remove_prefix(1);
    }
    while (!text.empty() && (text.back() == ' ' || text.back() == '\r')) {
        text.remove_suffix(1);
    }
    const auto first = text.find(':');
    if (first == std::string_view::npos) {
        return std::nullopt;
    }
    const auto second = text.find(':', first + 1);
    const auto h = parse_int(text.substr(0, first));
    const auto m =
        parse_int(second == std::string_view::npos ? text.substr(first + 1)
                                                   : text.substr(first + 1, second - first - 1));
    std::optional<int> s = 0;
    if (second != std::string_view::npos) {
        s = parse_int(text.substr(second + 1));
    }
    if (!h || !m || !s || *m > 59 || *s > 59 || *h > 47) {
        return std::nullopt;
    }
    return hms(*h, *m, *s);
}

std::string format_time(Time t) {
    if (t >= kUnreachable) {
        return "--:--";
    }
    const int day = t / 86400;
    const int rem = t % 86400;
    char buf[32];
    const int h = rem / 3600;
    const int m = (rem % 3600) / 60;
    const int s = rem % 60;
    if (s != 0) {
        std::snprintf(buf, sizeof buf, "%02d:%02d:%02d", h, m, s);
    } else {
        std::snprintf(buf, sizeof buf, "%02d:%02d", h, m);
    }
    std::string out = buf;
    if (day > 0) {
        out += "+" + std::to_string(day);
    }
    return out;
}

std::string format_duration(Time d) {
    const int mins = (d + 59) / 60;
    char buf[32];
    if (mins >= 60) {
        std::snprintf(buf, sizeof buf, "%dh %02dm", mins / 60, mins % 60);
    } else {
        std::snprintf(buf, sizeof buf, "%dm", mins);
    }
    return buf;
}

}  // namespace rjp
