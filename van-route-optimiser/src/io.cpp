#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>

#include "vro/data.hpp"

namespace vro {

namespace {

/// Splits one CSV line (RFC 4180 quoting) into fields.
std::vector<std::string> split_csv(std::string_view line) {
    std::vector<std::string> out(1);
    bool quoted = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char c = line[i];
        if (quoted) {
            if (c == '"' && i + 1 < line.size() && line[i + 1] == '"') {
                out.back() += '"';
                ++i;
            } else if (c == '"') {
                quoted = false;
            } else {
                out.back() += c;
            }
        } else if (c == '"') {
            quoted = true;
        } else if (c == ',') {
            out.emplace_back();
        } else if (c != '\r') {
            out.back() += c;
        }
    }
    return out;
}

std::string quote(const std::string& s) {
    if (s.find_first_of(",\"") == std::string::npos) return s;
    std::string q = "\"";
    for (const char c : s) {
        if (c == '"') q += '"';
        q += c;
    }
    return q + '"';
}

template <class T>
bool parse_number(const std::string& s, T& out) {
    const auto* end = s.data() + s.size();
    const auto [ptr, ec] = std::from_chars(s.data(), end, out);
    return ec == std::errc{} && ptr == end;
}

bool parse_double(const std::string& s, double& out) {
    // std::from_chars for double is missing from older libc++; strtod is portable.
    if (s.empty()) return false;
    char* end = nullptr;
    out = std::strtod(s.c_str(), &end);
    return end == s.c_str() + s.size();
}

std::string fmt_coord(double v) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.6f", v);
    return buf;
}

}  // namespace

void write_stops_csv(const std::filesystem::path& path, const DeliveryDay& day) {
    std::ofstream out(path);
    out << "kind,id,town,lat,lon,parcels,ready,due,service_s\n";
    auto row = [&](const char* kind, const Stop& s) {
        out << kind << ',' << quote(s.id) << ',' << quote(s.town) << ',' << fmt_coord(s.loc.lat)
            << ',' << fmt_coord(s.loc.lon) << ',' << s.demand << ',' << format_hhmm(s.ready) << ','
            << format_hhmm(s.due) << ',' << s.service << '\n';
    };
    row("depot", day.depot);
    for (const auto& c : day.customers) row("customer", c);
}

Result<DeliveryDay> read_stops_csv(const std::filesystem::path& path) {
    std::ifstream in(path);
    if (!in) return Error{"cannot open " + path.string()};
    std::string line;
    if (!std::getline(in, line)) return Error{path.string() + ": empty file"};
    if (line.rfind("\xEF\xBB\xBF", 0) == 0) line.erase(0, 3);  // UTF-8 byte order mark
    const auto header = split_csv(line);
    std::map<std::string, std::size_t> col;
    for (std::size_t i = 0; i < header.size(); ++i) col[header[i]] = i;
    for (const char* need :
         {"kind", "id", "town", "lat", "lon", "parcels", "ready", "due", "service_s"}) {
        if (!col.contains(need)) return Error{path.string() + ":1: missing column " + need};
    }

    DeliveryDay day;
    bool have_depot = false;
    std::vector<std::string> errors;
    for (int line_no = 2; std::getline(in, line); ++line_no) {
        if (line.empty() || line == "\r") continue;
        const auto f = split_csv(line);
        const std::string where = path.filename().string() + ":" + std::to_string(line_no);
        if (f.size() != header.size()) {
            errors.push_back(where + ": expected " + std::to_string(header.size()) + " fields");
            continue;
        }
        auto get = [&](const char* name) -> const std::string& { return f[col[name]]; };
        Stop s;
        s.id = get("id");
        s.town = get("town");
        const auto ready = parse_hhmm(get("ready"));
        const auto due = parse_hhmm(get("due"));
        if (!parse_double(get("lat"), s.loc.lat) || !parse_double(get("lon"), s.loc.lon)) {
            errors.push_back(where + ": bad coordinates");
        }
        if (!parse_number(get("parcels"), s.demand)) errors.push_back(where + ": bad parcels");
        if (!parse_number(get("service_s"), s.service)) errors.push_back(where + ": bad service_s");
        if (!ready || !due) {
            errors.push_back(where + ": times must be HH:MM");
        } else {
            s.ready = *ready;
            s.due = *due;
        }
        const std::string& kind = get("kind");
        if (kind == "depot") {
            if (have_depot) errors.push_back(where + ": second depot");
            have_depot = true;
            day.depot = std::move(s);
        } else if (kind == "customer") {
            day.customers.push_back(std::move(s));
        } else {
            errors.push_back(where + ": kind must be depot or customer");
        }
    }
    if (!have_depot) errors.push_back(path.filename().string() + ": no depot row");
    if (!errors.empty()) {
        std::ostringstream msg;
        for (std::size_t i = 0; i < errors.size() && i < 20; ++i)
            msg << (i ? "\n" : "") << errors[i];
        if (errors.size() > 20) msg << "\n... and " << errors.size() - 20 << " more";
        return Error{msg.str()};
    }
    return day;
}

void write_routes_csv(const std::filesystem::path& path, const Instance& inst,
                      const Solution& sol) {
    std::ofstream out(path);
    out << "van,seq,stop_id,town,arrive,start,leave,parcels_left\n";
    for (std::size_t r = 0; r < sol.routes.size(); ++r) {
        const auto& route = sol.routes[r];
        int left = 0;
        for (const int v : route) left += inst.stop(v).demand;
        Seconds t = inst.fleet().shift_start;
        int prev = 0;
        int seq = 1;
        for (const int v : route) {
            const Stop& s = inst.stop(v);
            const Seconds arrive = t + inst.travel(prev, v);
            const Seconds start = std::max(arrive, s.ready);
            t = start + s.service;
            left -= s.demand;
            out << r + 1 << ',' << seq++ << ',' << quote(s.id) << ',' << quote(s.town) << ','
                << format_hhmm(arrive) << ',' << format_hhmm(start) << ',' << format_hhmm(t) << ','
                << left << '\n';
            prev = v;
        }
    }
    for (const int v : sol.unassigned) {
        out << "unassigned,0," << quote(inst.stop(v).id) << ',' << quote(inst.stop(v).town)
            << ",,,," << inst.stop(v).demand << '\n';
    }
}

Result<Solution> read_routes_csv(const std::filesystem::path& path, const Instance& inst) {
    std::ifstream in(path);
    if (!in) return Error{"cannot open " + path.string()};
    std::map<std::string, int> by_id;
    for (int v = 1; v < inst.nodes(); ++v) by_id[inst.stop(v).id] = v;
    std::string line;
    std::getline(in, line);                  // header
    std::map<int, std::map<int, int>> vans;  // van -> seq -> node
    Solution sol;
    for (int line_no = 2; std::getline(in, line); ++line_no) {
        if (line.empty()) continue;
        const auto f = split_csv(line);
        const std::string where = path.filename().string() + ":" + std::to_string(line_no);
        if (f.size() < 3) return Error{where + ": expected at least van,seq,stop_id"};
        const auto it = by_id.find(f[2]);
        if (it == by_id.end()) return Error{where + ": unknown stop " + f[2]};
        if (f[0] == "unassigned") {
            sol.unassigned.push_back(it->second);
            continue;
        }
        int van = 0;
        int seq = 0;
        if (!parse_number(f[0], van) || !parse_number(f[1], seq) || van < 1 || seq < 1) {
            return Error{where + ": van and seq must be positive integers"};
        }
        if (!vans[van].emplace(seq, it->second).second) {
            return Error{where + ": van " + f[0] + " has seq " + f[1] + " twice"};
        }
    }
    for (const auto& [van, stops] : vans) {
        std::vector<int> route;
        for (const auto& [seq, node] : stops) route.push_back(node);
        sol.routes.push_back(std::move(route));
    }
    return sol;
}

}  // namespace vro
