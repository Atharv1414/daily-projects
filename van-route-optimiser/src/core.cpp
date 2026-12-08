#include "vro/core.hpp"

#include <cstdio>

namespace vro {

std::optional<Seconds> parse_hhmm(std::string_view text) {
    const auto colon = text.find(':');
    if (colon == std::string_view::npos || colon == 0 || colon > 2) return std::nullopt;
    const auto hh = text.substr(0, colon);
    const auto mm = text.substr(colon + 1);
    if (mm.size() != 2) return std::nullopt;
    int h = 0;
    for (const char c : hh) {
        if (c < '0' || c > '9') return std::nullopt;
        h = h * 10 + (c - '0');
    }
    int m = 0;
    for (const char c : mm) {
        if (c < '0' || c > '9') return std::nullopt;
        m = m * 10 + (c - '0');
    }
    if (h > 23 || m > 59) return std::nullopt;
    return hours(h) + minutes(m);
}

std::string format_hhmm(Seconds t) {
    if (t < 0) t = 0;
    const int h = t / 3600;
    const int m = (t % 3600) / 60;
    char buf[16];
    std::snprintf(buf, sizeof buf, "%02d:%02d", h, m);
    return buf;
}

std::string format_gbp(Pence pence) {
    const bool negative = pence < 0;
    if (negative) pence = -pence;
    std::string pounds = std::to_string(pence / 100);
    for (int i = static_cast<int>(pounds.size()) - 3; i > 0; i -= 3) {
        pounds.insert(idx(i), ",");
    }
    char frac[8];
    std::snprintf(frac, sizeof frac, ".%02d", static_cast<int>(pence % 100));
    return std::string(negative ? "-£" : "£") + pounds + frac;
}

}  // namespace vro
