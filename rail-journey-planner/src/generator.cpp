#include "rjp/generator.hpp"

#include <algorithm>
#include <cmath>
#include <random>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace rjp {
namespace {

struct StationDef {
    const char* code;
    const char* name;
    int change_min;
};

// A simplified GB intercity network. Codes follow the three-letter CRS style.
constexpr StationDef kStations[] = {
    {"KGX", "London Kings Cross", 15},
    {"STP", "London St Pancras", 15},
    {"EUS", "London Euston", 15},
    {"PAD", "London Paddington", 15},
    {"SVG", "Stevenage", 4},
    {"PBO", "Peterborough", 5},
    {"GRA", "Grantham", 4},
    {"NNG", "Newark North Gate", 4},
    {"RET", "Retford", 4},
    {"DON", "Doncaster", 6},
    {"WKF", "Wakefield Westgate", 5},
    {"LDS", "Leeds", 7},
    {"YRK", "York", 6},
    {"DAR", "Darlington", 5},
    {"DHM", "Durham", 4},
    {"NCL", "Newcastle", 6},
    {"BWK", "Berwick-upon-Tweed", 4},
    {"EDB", "Edinburgh Waverley", 10},
    {"HYM", "Haymarket", 4},
    {"FKK", "Falkirk High", 3},
    {"GLQ", "Glasgow Queen Street", 6},
    {"GLC", "Glasgow Central", 8},
    {"WFJ", "Watford Junction", 4},
    {"MKC", "Milton Keynes Central", 5},
    {"NMP", "Northampton", 4},
    {"RUG", "Rugby", 4},
    {"COV", "Coventry", 5},
    {"BHI", "Birmingham International", 5},
    {"BHM", "Birmingham New Street", 10},
    {"WVH", "Wolverhampton", 5},
    {"STA", "Stafford", 4},
    {"STK", "Stoke-on-Trent", 5},
    {"MAC", "Macclesfield", 4},
    {"SPT", "Stockport", 5},
    {"MAN", "Manchester Piccadilly", 10},
    {"CRE", "Crewe", 6},
    {"WBQ", "Warrington Bank Quay", 4},
    {"WGN", "Wigan North Western", 4},
    {"PRE", "Preston", 6},
    {"LAN", "Lancaster", 4},
    {"OXN", "Oxenholme Lake District", 3},
    {"PNR", "Penrith North Lakes", 3},
    {"CAR", "Carlisle", 6},
    {"LUT", "Luton", 4},
    {"BDM", "Bedford", 4},
    {"WEL", "Wellingborough", 3},
    {"KET", "Kettering", 4},
    {"MHR", "Market Harborough", 3},
    {"LEI", "Leicester", 5},
    {"LBO", "Loughborough", 4},
    {"DBY", "Derby", 6},
    {"CHD", "Chesterfield", 4},
    {"SHF", "Sheffield", 7},
    {"RDG", "Reading", 8},
    {"DID", "Didcot Parkway", 4},
    {"SWI", "Swindon", 5},
    {"CPM", "Chippenham", 4},
    {"BTH", "Bath Spa", 4},
    {"BRI", "Bristol Temple Meads", 8},
    {"BPW", "Bristol Parkway", 5},
    {"NWP", "Newport", 5},
    {"CDF", "Cardiff Central", 8},
    {"SWA", "Swansea", 5},
    {"CNM", "Cheltenham Spa", 4},
    {"LIV", "Liverpool Lime Street", 8},
    {"HUD", "Huddersfield", 5},
    {"DEW", "Dewsbury", 3},
    {"EDL", "Edale", 3},
    {"HOP", "Hope (Derbyshire)", 3},
    {"MBR", "Middlesbrough", 4},
    {"TBY", "Thornaby", 3},
    {"SCA", "Scarborough", 4},
    {"MLT", "Malton", 3},
};

struct Segment {
    const char* code;
    int minutes_from_previous;
};

struct Pattern {
    const char* name;
    char klass;                      // headcode class: '1' express, '2' stopping
    std::vector<std::string> calls;  // empty = all stations on the line
    int headway_min;
    int offset_min;
    bool peak_extras;
};

struct LineDef {
    const char* op;
    char letter;  // headcode destination letter
    std::vector<Segment> segments;
    std::vector<Pattern> patterns;
};

std::vector<LineDef> lines() {
    using P = Pattern;
    return {
        {"EC",
         'S',
         {{"KGX", 0},
          {"SVG", 20},
          {"PBO", 25},
          {"GRA", 22},
          {"NNG", 10},
          {"RET", 15},
          {"DON", 17},
          {"YRK", 23},
          {"DAR", 28},
          {"DHM", 16},
          {"NCL", 14},
          {"BWK", 45},
          {"EDB", 40}},
         {P{"flying", '1', {"KGX", "YRK", "NCL", "EDB"}, 60, 0, false},
          P{"semi-fast",
            '1',
            {"KGX", "PBO", "GRA", "NNG", "DON", "YRK", "DAR", "DHM", "NCL", "BWK", "EDB"},
            60,
            30,
            false},
          P{"outer", '2', {"KGX", "SVG", "PBO"}, 30, 10, true}}},
        {"EC",
         'D',
         {{"KGX", 0},
          {"SVG", 20},
          {"PBO", 25},
          {"GRA", 22},
          {"NNG", 10},
          {"RET", 15},
          {"DON", 17},
          {"WKF", 20},
          {"LDS", 13}},
         {P{"leeds", '1', {"KGX", "SVG", "PBO", "GRA", "DON", "WKF", "LDS"}, 60, 5, false},
          P{"retford", '1', {"KGX", "NNG", "RET", "DON", "WKF", "LDS"}, 120, 35, false}}},
        {"AW",
         'S',
         {{"EUS", 0},
          {"WFJ", 15},
          {"MKC", 22},
          {"RUG", 20},
          {"STA", 35},
          {"CRE", 18},
          {"WBQ", 22},
          {"WGN", 12},
          {"PRE", 14},
          {"LAN", 17},
          {"OXN", 20},
          {"PNR", 25},
          {"CAR", 15},
          {"GLC", 75}},
         {P{"glasgow",
            '1',
            {"EUS", "CRE", "WBQ", "WGN", "PRE", "LAN", "CAR", "GLC"},
            60,
            30,
            false},
          P{"lakes",
            '1',
            {"EUS", "MKC", "RUG", "STA", "CRE", "WBQ", "WGN", "PRE", "LAN", "OXN", "PNR", "CAR",
             "GLC"},
            120,
            10,
            false}}},
        {"AW",
         'H',
         {{"EUS", 0}, {"MKC", 32}, {"STK", 50}, {"MAC", 18}, {"SPT", 12}, {"MAN", 9}},
         {P{"manchester", '1', {"EUS", "STK", "MAC", "SPT", "MAN"}, 30, 0, false},
          P{"manchester-mk", '1', {}, 60, 20, false}}},
        {"AW",
         'G',
         {{"EUS", 0},
          {"WFJ", 15},
          {"MKC", 20},
          {"NMP", 15},
          {"RUG", 20},
          {"COV", 13},
          {"BHI", 10},
          {"BHM", 12},
          {"WVH", 18}},
         {P{"birmingham", '1', {"EUS", "COV", "BHI", "BHM", "WVH"}, 30, 3, false},
          P{"stopping", '2', {}, 30, 13, true}}},
        {"EM",
         'D',
         {{"STP", 0},
          {"LUT", 25},
          {"BDM", 15},
          {"WEL", 13},
          {"KET", 7},
          {"MHR", 12},
          {"LEI", 15},
          {"LBO", 10},
          {"DBY", 15},
          {"CHD", 20},
          {"SHF", 13}},
         {P{"fast", '1', {"STP", "LEI", "LBO", "DBY", "CHD", "SHF"}, 60, 0, false},
          P{"semi", '1', {}, 60, 30, true}}},
        {"GW",
         'C',
         {{"PAD", 0}, {"RDG", 25}, {"DID", 15}, {"SWI", 18}, {"CPM", 15}, {"BTH", 12}, {"BRI", 13}},
         {P{"bristol", '1', {"PAD", "RDG", "SWI", "BTH", "BRI"}, 30, 0, false},
          P{"bristol-stopping", '2', {}, 60, 15, true}}},
        {"GW",
         'B',
         {{"PAD", 0},
          {"RDG", 25},
          {"DID", 15},
          {"SWI", 18},
          {"BPW", 22},
          {"NWP", 20},
          {"CDF", 12},
          {"SWA", 50}},
         {P{"wales",
            '1',
            {"PAD", "RDG", "DID", "SWI", "BPW", "NWP", "CDF", "SWA"},
            60,
            45,
            false}}},
        {"XC",
         'E',
         {{"BRI", 0},
          {"CNM", 40},
          {"BHM", 45},
          {"DBY", 40},
          {"SHF", 32},
          {"LDS", 40},
          {"YRK", 25},
          {"DAR", 30},
          {"DHM", 18},
          {"NCL", 15}},
         {P{"northeast", '1', {}, 60, 20, false}}},
        {"XC",
         'M',
         {{"BHM", 0}, {"WVH", 18}, {"STA", 16}, {"STK", 18}, {"MAC", 18}, {"SPT", 12}, {"MAN", 9}},
         {P{"manchester", '1', {}, 60, 40, false}}},
        {"TP",
         'E',
         {{"LIV", 0},
          {"MAN", 50},
          {"HUD", 30},
          {"DEW", 8},
          {"LDS", 12},
          {"YRK", 25},
          {"MLT", 25},
          {"SCA", 25}},
         {P{"express", '1', {"LIV", "MAN", "HUD", "LDS", "YRK", "MLT", "SCA"}, 60, 15, false},
          P{"stopping", '2', {"MAN", "HUD", "DEW", "LDS"}, 60, 45, true}}},
        {"TP",
         'N',
         {{"MAN", 0}, {"HUD", 30}, {"LDS", 20}, {"YRK", 25}, {"DAR", 30}, {"TBY", 25}, {"MBR", 6}},
         {P{"teesside", '1', {}, 60, 5, false}}},
        {"TP",
         'S',
         {{"MAN", 0},
          {"WGN", 30},
          {"PRE", 14},
          {"LAN", 17},
          {"OXN", 20},
          {"PNR", 25},
          {"CAR", 15},
          {"EDB", 80}},
         {P{"scotland", '1', {"MAN", "PRE", "LAN", "OXN", "PNR", "CAR", "EDB"}, 120, 50, false}}},
        {"NT",
         'L',
         {{"LDS", 0}, {"WKF", 13}, {"DON", 22}, {"SHF", 22}},
         {P{"leeds-sheffield", '2', {}, 60, 25, true}}},
        {"NT",
         'H',
         {{"MAN", 0}, {"SPT", 9}, {"EDL", 30}, {"HOP", 7}, {"SHF", 22}},
         {P{"hope-valley", '2', {}, 60, 10, true}}},
        {"SR",
         'G',
         {{"EDB", 0}, {"HYM", 4}, {"FKK", 22}, {"GLQ", 24}},
         {P{"shuttle", '1', {}, 15, 0, false}}},
    };
}

struct Footdef {
    const char* a;
    const char* b;
    int minutes;
};
// Cross-city transfers: walking or one Underground/bus hop, including the station time.
constexpr Footdef kFootpaths[] = {
    {"KGX", "STP", 8},  {"KGX", "EUS", 15}, {"STP", "EUS", 13}, {"PAD", "KGX", 30},
    {"PAD", "EUS", 28}, {"PAD", "STP", 30}, {"GLC", "GLQ", 10}, {"EDB", "HYM", 25},
};

class Builder {
  public:
    explicit Builder(const GeneratorConfig& cfg) : cfg_(cfg), rng_(cfg.seed) {
        for (const auto& s : kStations) {
            ids_.emplace(s.code, static_cast<StationId>(stations_.size()));
            stations_.push_back(Station{s.code, s.name, minutes(s.change_min)});
        }
    }

    Network build() {
        for (const auto& line : lines()) {
            for (const auto& pattern : line.patterns) {
                add_pattern(line, pattern, false);
                add_pattern(line, pattern, true);
            }
        }
        std::vector<Footpath> paths;
        for (const auto& f : kFootpaths) {
            paths.push_back(Footpath{id(f.a), id(f.b), minutes(f.minutes)});
            paths.push_back(Footpath{id(f.b), id(f.a), minutes(f.minutes)});
        }
        auto net = Network::build(std::move(stations_), std::move(trips_), std::move(paths));
        if (!net) {
            throw std::logic_error("generator produced an invalid network: " + net.error().message);
        }
        return std::move(net).value();
    }

  private:
    StationId id(const std::string& code) const {
        const auto it = ids_.find(code);
        if (it == ids_.end()) {
            throw std::logic_error("unknown station in generator: " + code);
        }
        return it->second;
    }

    void add_pattern(const LineDef& line, const Pattern& p, bool reverse) {
        std::vector<Segment> segs = line.segments;
        // Cumulative minutes along the line and the calling points of this pattern.
        std::vector<int> cumulative;
        int total = 0;
        for (const auto& s : segs) {
            total += s.minutes_from_previous;
            cumulative.push_back(total);
        }
        std::vector<std::size_t> calls;
        for (std::size_t i = 0; i < segs.size(); ++i) {
            const bool calls_here = p.calls.empty() || std::find(p.calls.begin(), p.calls.end(),
                                                                 segs[i].code) != p.calls.end();
            if (calls_here) {
                calls.push_back(i);
            }
        }
        if (reverse) {
            std::reverse(calls.begin(), calls.end());
        }

        const int headway =
            std::max(5, static_cast<int>(std::lround(p.headway_min / cfg_.density)));
        std::vector<Time> starts;
        for (Time t = cfg_.first_departure + minutes(p.offset_min + (reverse ? 7 : 0));
             t <= cfg_.last_departure; t += minutes(headway)) {
            starts.push_back(t);
        }
        if (p.peak_extras && cfg_.peak_extras) {
            const Time half = minutes(headway) / 2;
            std::vector<Time> extras;
            for (const Time base : starts) {
                const Time extra = base + half;
                const bool am = extra >= hms(7, 0) && extra <= hms(9, 0);
                const bool pm = extra >= hms(16, 30) && extra <= hms(18, 45);
                if (am || pm) {
                    extras.push_back(extra);
                }
            }
            starts.insert(starts.end(), extras.begin(), extras.end());
            std::sort(starts.begin(), starts.end());
        }

        for (const Time start : starts) {
            Trip trip;
            trip.operator_code = line.op;
            trip.id = next_id(p.klass, line.letter, reverse);
            Time t = start;
            for (std::size_t k = 0; k < calls.size(); ++k) {
                const std::size_t i = calls[k];
                const std::string code = segs[i].code;
                if (k == 0) {
                    trip.stops.push_back(StopTime{id(code), t, t});
                    continue;
                }
                const std::size_t prev = calls[k - 1];
                const int run_min = std::abs(cumulative[i] - cumulative[prev]);
                const int skipped = static_cast<int>(std::max(i, prev) - std::min(i, prev)) - 1;
                // Not stopping saves braking and acceleration time.
                const int adjusted = std::max(3, run_min - 2 * skipped);
                const Time run = std::max<Time>(minutes(2), minutes(adjusted) + jitter());
                const Time arrive = t + run;
                const bool big = stations_[id(code)].min_change >= minutes(8);
                const Time dwell = k + 1 == calls.size() ? 0 : minutes(big ? 3 : 1);
                trip.stops.push_back(StopTime{id(code), arrive, arrive + dwell});
                t = arrive + dwell;
            }
            trips_.push_back(std::move(trip));
        }
    }

    /// Portable jitter: std::uniform_int_distribution differs between standard libraries,
    /// which would make the "same seed, same timetable" promise false across compilers.
    Time jitter() {
        const auto span = static_cast<std::uint64_t>(2 * cfg_.jitter_minutes + 1);
        return minutes(static_cast<int>(rng_() % span) - cfg_.jitter_minutes);
    }

    std::string next_id(char klass, char letter, bool reverse) {
        // Real headcodes repeat across the country; ours add a suffix to stay unique.
        const char dest = reverse ? static_cast<char>(letter == 'S' ? 'A' : letter + 1) : letter;
        std::string base = std::string(1, klass) + dest;
        int& n = counters_[base];
        std::string candidate;
        do {
            const int number = n % 100;
            const int round = n / 100;
            candidate = base + (number < 10 ? "0" : "") + std::to_string(number);
            if (round > 0) {
                candidate += static_cast<char>('a' + round - 1);
            }
            ++n;
        } while (!used_.insert(candidate).second);
        return candidate;
    }

    const GeneratorConfig& cfg_;
    std::mt19937_64 rng_;
    std::vector<Station> stations_;
    std::vector<Trip> trips_;
    std::unordered_map<std::string, StationId> ids_;
    std::unordered_map<std::string, int> counters_;
    std::unordered_set<std::string> used_;
};

}  // namespace

Network generate_network(const GeneratorConfig& config) {
    if (config.density <= 0.0) {
        throw std::invalid_argument("density must be positive");
    }
    Builder builder(config);
    return builder.build();
}

}  // namespace rjp
