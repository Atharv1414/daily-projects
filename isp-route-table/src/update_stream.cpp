#include "rte/update_stream.hpp"

#include <charconv>
#include <cstdio>

namespace rte {

namespace {

std::vector<std::string_view> split(std::string_view text, char sep) {
    std::vector<std::string_view> parts;
    std::size_t start = 0;
    while (true) {
        const auto pos = text.find(sep, start);
        parts.push_back(text.substr(start, pos == std::string_view::npos ? pos : pos - start));
        if (pos == std::string_view::npos) {
            return parts;
        }
        start = pos + 1;
    }
}

template <typename T>
bool parse_uint(std::string_view text, T& out) {
    if (text.empty()) {
        return false;
    }
    const auto* end = text.data() + text.size();
    const auto [ptr, ec] = std::from_chars(text.data(), end, out);
    return ec == std::errc{} && ptr == end;
}

bool parse_time(std::string_view text, double& out) {
    // from_chars for double is missing from older libc++; parse "secs[.frac]".
    const auto dot = text.find('.');
    std::uint64_t whole = 0;
    if (!parse_uint(text.substr(0, dot), whole)) {
        return false;
    }
    out = static_cast<double>(whole);
    if (dot != std::string_view::npos) {
        const auto frac = text.substr(dot + 1);
        std::uint64_t digits = 0;
        if (frac.size() > 9 || !parse_uint(frac, digits)) {
            return false;
        }
        double scale = 1.0;
        for (std::size_t i = 0; i < frac.size(); ++i) {
            scale *= 10.0;
        }
        out += static_cast<double>(digits) / scale;
    }
    return true;
}

}  // namespace

Result<Event> parse_event(std::string_view line) {
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) {
        line.remove_suffix(1);
    }
    const auto f = split(line, '|');
    if (f.size() < 3) {
        return make_error("expected at least TIME|TYPE|PEER");
    }
    Event e;
    if (!parse_time(f[0], e.time)) {
        return make_error("bad timestamp '" + std::string(f[0]) + "'");
    }
    if (!parse_uint(f[2], e.peer)) {
        return make_error("bad peer id '" + std::string(f[2]) + "'");
    }
    const auto type = f[1];
    if (type == "DOWN" || type == "UP") {
        if (f.size() != 3) {
            return make_error("session events have 3 fields");
        }
        e.kind = type == "DOWN" ? Event::Kind::PeerDown : Event::Kind::PeerUp;
        return e;
    }
    if (type != "A" && type != "W") {
        return make_error("unknown event type '" + std::string(type) + "'");
    }
    if (f.size() < 4) {
        return make_error("missing prefix");
    }
    auto prefix = parse_prefix(f[3]);
    if (!prefix) {
        return prefix.error();
    }
    e.prefix = *prefix;
    if (type == "W") {
        if (f.size() != 4) {
            return make_error("withdrawals have 4 fields");
        }
        e.kind = Event::Kind::Withdraw;
        return e;
    }
    if (f.size() != 9) {
        return make_error("announcements have 9 fields, got " + std::to_string(f.size()));
    }
    e.kind = Event::Kind::Announce;
    auto nh = parse_addr(f[4]);
    if (!nh) {
        return make_error("bad next hop: " + nh.error().message);
    }
    e.attrs.next_hop = *nh;
    if (!f[5].empty()) {
        for (const auto as_text : split(f[5], ' ')) {
            Asn as = 0;
            if (!parse_uint(as_text, as)) {
                return make_error("bad AS number '" + std::string(as_text) + "'");
            }
            e.attrs.as_path.push_back(as);
        }
    }
    if (!parse_uint(f[6], e.attrs.local_pref) || !parse_uint(f[7], e.attrs.med)) {
        return make_error("bad LOCAL_PREF or MED");
    }
    if (f[8] == "i") {
        e.attrs.origin = Origin::Igp;
    } else if (f[8] == "e") {
        e.attrs.origin = Origin::Egp;
    } else if (f[8] == "?") {
        e.attrs.origin = Origin::Incomplete;
    } else {
        return make_error("bad origin '" + std::string(f[8]) + "'");
    }
    return e;
}

std::string format_event(const Event& e) {
    char time_buf[32];
    std::snprintf(time_buf, sizeof time_buf, "%.3f", e.time);
    std::string out = time_buf;
    const auto peer = std::to_string(e.peer);
    switch (e.kind) {
        case Event::Kind::PeerDown:
            return out + "|DOWN|" + peer;
        case Event::Kind::PeerUp:
            return out + "|UP|" + peer;
        case Event::Kind::Withdraw:
            return out + "|W|" + peer + "|" + format_prefix(e.prefix);
        case Event::Kind::Announce:
            break;
    }
    out += "|A|" + peer + "|" + format_prefix(e.prefix) + "|" + format_addr(e.attrs.next_hop) + "|";
    for (std::size_t i = 0; i < e.attrs.as_path.size(); ++i) {
        if (i > 0) {
            out += ' ';
        }
        out += std::to_string(e.attrs.as_path[i]);
    }
    out += "|" + std::to_string(e.attrs.local_pref) + "|" + std::to_string(e.attrs.med) + "|";
    out += to_string(e.attrs.origin);
    return out;
}

ParseReport read_events(std::istream& in) {
    ParseReport report;
    std::string line;
    while (std::getline(in, line)) {
        ++report.lines;
        if (line.empty() || line.front() == '#') {
            ++report.skipped;
            continue;
        }
        auto event = parse_event(line);
        if (!event) {
            ++report.error_count;
            if (report.errors.size() < 20) {
                report.errors.push_back("line " + std::to_string(report.lines) + ": " +
                                        event.error().message);
            }
            continue;
        }
        report.events.push_back(std::move(event).value());
    }
    return report;
}

void write_events(std::ostream& out, const std::vector<Event>& events) {
    for (const auto& e : events) {
        out << format_event(e) << '\n';
    }
}

}  // namespace rte
