#include "rjp/gtfs.hpp"

#include <algorithm>
#include <charconv>
#include <cstdio>
#include <fstream>
#include <map>
#include <optional>
#include <unordered_map>

namespace rjp {
namespace {

struct Table {
    std::string file;
    std::vector<std::string> header;
    std::vector<std::vector<std::string>> rows;
    std::vector<std::size_t> line_numbers;

    [[nodiscard]] std::optional<std::size_t> column(std::string_view name) const {
        for (std::size_t i = 0; i < header.size(); ++i) {
            if (header[i] == name) {
                return i;
            }
        }
        return std::nullopt;
    }
    [[nodiscard]] std::string where(std::size_t row) const {
        return file + ":" + std::to_string(line_numbers[row]);
    }
};

Result<Table> read_table(const std::filesystem::path& path, bool required) {
    Table t;
    t.file = path.filename().string();
    std::ifstream in(path);
    if (!in) {
        if (required) {
            return Error{"missing required file " + path.string()};
        }
        return t;
    }
    std::string line;
    std::size_t number = 0;
    while (std::getline(in, line)) {
        ++number;
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        if (number == 1 && line.size() >= 3 && line.compare(0, 3, "\xEF\xBB\xBF") == 0) {
            line.erase(0, 3);  // UTF-8 byte order mark
        }
        if (line.empty()) {
            continue;
        }
        auto fields = split_csv_line(line);
        if (!fields) {
            return Error{t.file + ":" + std::to_string(number) + ": " + fields.error().message};
        }
        if (t.header.empty()) {
            t.header = std::move(fields).value();
            continue;
        }
        if (fields.value().size() != t.header.size()) {
            return Error{t.file + ":" + std::to_string(number) + ": expected " +
                         std::to_string(t.header.size()) + " fields, found " +
                         std::to_string(fields.value().size())};
        }
        t.rows.push_back(std::move(fields).value());
        t.line_numbers.push_back(number);
    }
    return t;
}

Result<std::vector<std::size_t>> require_columns(const Table& t,
                                                 std::initializer_list<std::string_view> names) {
    std::vector<std::size_t> idx;
    for (const auto name : names) {
        const auto c = t.column(name);
        if (!c) {
            return Error{t.file + ": missing column " + std::string(name)};
        }
        idx.push_back(*c);
    }
    return idx;
}

std::optional<int> parse_non_negative(const std::string& s) {
    int v = 0;
    const auto* end = s.data() + s.size();
    auto [ptr, ec] = std::from_chars(s.data(), end, v);
    if (s.empty() || ec != std::errc{} || ptr != end || v < 0) {
        return std::nullopt;
    }
    return v;
}

std::string quote(const std::string& s) {
    if (s.find_first_of(",\"") == std::string::npos) {
        return s;
    }
    std::string out = "\"";
    for (const char c : s) {
        out += c;
        if (c == '"') {
            out += '"';
        }
    }
    return out + "\"";
}

}  // namespace

Result<std::vector<std::string>> split_csv_line(std::string_view line) {
    std::vector<std::string> out;
    std::string cur;
    bool quoted = false;
    bool was_quoted = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char c = line[i];
        if (quoted) {
            if (c == '"') {
                if (i + 1 < line.size() && line[i + 1] == '"') {
                    cur += '"';
                    ++i;
                } else {
                    quoted = false;
                }
            } else {
                cur += c;
            }
        } else if (c == '"') {
            if (!cur.empty() || was_quoted) {
                return Error{"unexpected quote inside a field"};
            }
            quoted = true;
            was_quoted = true;
        } else if (c == ',') {
            out.push_back(std::move(cur));
            cur.clear();
            was_quoted = false;
        } else {
            if (was_quoted) {
                return Error{"text after a closing quote"};
            }
            cur += c;
        }
    }
    if (quoted) {
        return Error{"unterminated quoted field"};
    }
    out.push_back(std::move(cur));
    return out;
}

std::string gtfs_time(Time t) {
    char buf[16];
    std::snprintf(buf, sizeof buf, "%02d:%02d:%02d", t / 3600, (t % 3600) / 60, t % 60);
    return buf;
}

Result<Network> load_gtfs(const std::filesystem::path& dir) {
    auto stops_t = read_table(dir / "stops.txt", true);
    if (!stops_t) return stops_t.error();
    auto trips_t = read_table(dir / "trips.txt", true);
    if (!trips_t) return trips_t.error();
    auto times_t = read_table(dir / "stop_times.txt", true);
    if (!times_t) return times_t.error();
    auto transfers_t = read_table(dir / "transfers.txt", false);
    if (!transfers_t) return transfers_t.error();

    // stops
    const auto& st = stops_t.value();
    auto sc = require_columns(st, {"stop_id", "stop_name"});
    if (!sc) return sc.error();
    std::vector<Station> stations;
    std::unordered_map<std::string, StationId> station_ids;
    for (std::size_t r = 0; r < st.rows.size(); ++r) {
        const auto& row = st.rows[r];
        const auto& code = row[sc.value()[0]];
        if (code.empty()) {
            return Error{st.where(r) + ": empty stop_id"};
        }
        if (!station_ids.emplace(code, static_cast<StationId>(stations.size())).second) {
            return Error{st.where(r) + ": duplicate stop_id " + code};
        }
        stations.push_back(Station{code, row[sc.value()[1]], minutes(5)});
    }

    // trips
    const auto& tt = trips_t.value();
    auto tc = require_columns(tt, {"trip_id"});
    if (!tc) return tc.error();
    const auto agency_col = tt.column("agency_id");
    std::vector<Trip> trips;
    std::unordered_map<std::string, TripId> trip_ids;
    for (std::size_t r = 0; r < tt.rows.size(); ++r) {
        const auto& row = tt.rows[r];
        const auto& id = row[tc.value()[0]];
        if (!trip_ids.emplace(id, static_cast<TripId>(trips.size())).second) {
            return Error{tt.where(r) + ": duplicate trip_id " + id};
        }
        trips.push_back(Trip{id, agency_col ? row[*agency_col] : "", {}});
    }

    // stop_times, ordered by stop_sequence within each trip
    const auto& mt = times_t.value();
    auto mc = require_columns(
        mt, {"trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"});
    if (!mc) return mc.error();
    std::vector<std::map<int, StopTime>> calls(trips.size());
    for (std::size_t r = 0; r < mt.rows.size(); ++r) {
        const auto& row = mt.rows[r];
        const auto& c = mc.value();
        const auto trip = trip_ids.find(row[c[0]]);
        if (trip == trip_ids.end()) {
            return Error{mt.where(r) + ": unknown trip_id " + row[c[0]]};
        }
        const auto station = station_ids.find(row[c[3]]);
        if (station == station_ids.end()) {
            return Error{mt.where(r) + ": unknown stop_id " + row[c[3]]};
        }
        const auto arr = parse_time(row[c[1]]);
        const auto dep = parse_time(row[c[2]]);
        const auto seq = parse_non_negative(row[c[4]]);
        if (!arr || !dep) {
            return Error{mt.where(r) + ": bad time"};
        }
        if (!seq) {
            return Error{mt.where(r) + ": bad stop_sequence"};
        }
        if (!calls[trip->second].emplace(*seq, StopTime{station->second, *arr, *dep}).second) {
            return Error{mt.where(r) + ": duplicate stop_sequence in trip " + row[c[0]]};
        }
    }
    for (std::size_t t = 0; t < trips.size(); ++t) {
        for (const auto& [seq, call] : calls[t]) {
            trips[t].stops.push_back(call);
        }
    }

    // transfers
    std::vector<Footpath> footpaths;
    const auto& xt = transfers_t.value();
    if (!xt.header.empty()) {
        auto xc = require_columns(xt, {"from_stop_id", "to_stop_id", "min_transfer_time"});
        if (!xc) return xc.error();
        for (std::size_t r = 0; r < xt.rows.size(); ++r) {
            const auto& row = xt.rows[r];
            const auto from = station_ids.find(row[xc.value()[0]]);
            const auto to = station_ids.find(row[xc.value()[1]]);
            const auto secs = parse_non_negative(row[xc.value()[2]]);
            if (from == station_ids.end() || to == station_ids.end()) {
                return Error{xt.where(r) + ": unknown stop in transfer"};
            }
            if (!secs) {
                return Error{xt.where(r) + ": bad min_transfer_time"};
            }
            if (from->second == to->second) {
                stations[from->second].min_change = static_cast<Time>(*secs);
            } else {
                footpaths.push_back(Footpath{from->second, to->second, static_cast<Time>(*secs)});
            }
        }
    }
    return Network::build(std::move(stations), std::move(trips), std::move(footpaths));
}

void write_gtfs(const Network& net, const std::filesystem::path& dir) {
    std::filesystem::create_directories(dir);
    std::ofstream stops(dir / "stops.txt");
    stops << "stop_id,stop_name\n";
    for (const auto& s : net.stations()) {
        stops << quote(s.code) << ',' << quote(s.name) << '\n';
    }
    std::ofstream trips(dir / "trips.txt");
    trips << "trip_id,agency_id\n";
    std::ofstream times(dir / "stop_times.txt");
    times << "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n";
    for (const auto& t : net.trips()) {
        trips << quote(t.id) << ',' << quote(t.operator_code) << '\n';
        for (std::size_t i = 0; i < t.stops.size(); ++i) {
            const auto& call = t.stops[i];
            times << quote(t.id) << ',' << gtfs_time(call.arrival) << ','
                  << gtfs_time(call.departure) << ',' << quote(net.station(call.station).code)
                  << ',' << (i + 1) << '\n';
        }
    }
    std::ofstream transfers(dir / "transfers.txt");
    transfers << "from_stop_id,to_stop_id,transfer_type,min_transfer_time\n";
    for (const auto& s : net.stations()) {
        transfers << quote(s.code) << ',' << quote(s.code) << ",2," << s.min_change << '\n';
    }
    for (const auto& f : net.footpaths()) {
        transfers << quote(net.station(f.from).code) << ',' << quote(net.station(f.to).code)
                  << ",2," << f.duration << '\n';
    }
}

}  // namespace rjp
