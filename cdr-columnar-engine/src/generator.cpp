#include "cdrq/generator.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <string>
#include <string_view>
#include <vector>

#include "cdrq/csv.hpp"

namespace cdrq {

namespace {

struct Region {
    std::string_view name;
    std::string_view prefix;
    unsigned cells;
    double weight;
};

constexpr std::array<Region, 10> kRegions{{
    {"London", "LDN", 900, 0.22},
    {"South East", "SEA", 600, 0.14},
    {"North West", "NWE", 500, 0.12},
    {"West Midlands", "WMD", 400, 0.09},
    {"Yorkshire", "YRK", 400, 0.09},
    {"Scotland", "SCO", 450, 0.09},
    {"South West", "SWE", 350, 0.08},
    {"East of England", "EOE", 350, 0.08},
    {"Wales", "WAL", 250, 0.05},
    {"Northern Ireland", "NIR", 150, 0.04},
}};

constexpr std::array<std::string_view, 4> kTariffs{"PAYG", "SIM-only", "Contract", "Business"};
constexpr std::array<double, 4> kTariffWeights{0.18, 0.34, 0.38, 0.10};
constexpr std::array<std::string_view, 6> kRoaming{"FR", "ES", "IE", "US", "DE", "IT"};

// Relative traffic by hour of day (UK time; generator treats timestamps as UTC).
constexpr std::array<double, 24> kHourly{0.2, 0.12, 0.08, 0.06, 0.06, 0.1,  0.3, 0.7,
                                         1.0, 1.0,  1.0,  1.05, 1.1,  1.05, 1.0, 1.0,
                                         1.1, 1.3,  1.35, 1.3,  1.2,  1.0,  0.7, 0.4};

template <std::size_t N>
std::size_t pick_weighted(Rng& rng, const std::array<double, N>& weights) {
    double total = 0;
    for (const double w : weights) {
        total += w;
    }
    double x = rng.uniform() * total;
    for (std::size_t i = 0; i < N; ++i) {
        x -= weights[i];
        if (x < 0) {
            return i;
        }
    }
    return N - 1;
}

std::size_t pick_region(Rng& rng) {
    std::array<double, kRegions.size()> w{};
    for (std::size_t i = 0; i < kRegions.size(); ++i) {
        w[i] = kRegions[i].weight;
    }
    return pick_weighted(rng, w);
}

std::string padded(std::string_view prefix, std::uint64_t n, int width) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%0*llu", width, static_cast<unsigned long long>(n));
    return std::string(prefix) + buf;
}

}  // namespace

Schema cdr_schema() {
    return Schema({
        {"record_id", ColumnType::Int64},
        {"started_at", ColumnType::Timestamp},
        {"subscriber", ColumnType::String},
        {"event_type", ColumnType::String},
        {"direction", ColumnType::String},
        {"tariff", ColumnType::String},
        {"region", ColumnType::String},
        {"cell_id", ColumnType::String},
        {"country", ColumnType::String},
        {"duration_s", ColumnType::Int64},
        {"data_mb", ColumnType::Float64},
        {"charge_pence", ColumnType::Int64},
        {"dropped", ColumnType::Int64},
    });
}

std::size_t generate_cdr_csv(std::ostream& out, const GeneratorOptions& options) {
    Rng rng(options.seed);
    std::vector<std::string> header;
    const Schema schema = cdr_schema();  // keep alive: columns() returns a reference
    for (const ColumnDef& c : schema.columns()) {
        header.push_back(c.name);
    }
    write_csv_row(out, header);

    // Each subscriber has a home region and a tariff for the whole period.
    struct Sub {
        std::size_t region;
        std::size_t tariff;
        double activity;
    };
    std::vector<Sub> subs(options.subscribers == 0 ? 1 : options.subscribers);
    for (Sub& s : subs) {
        s.region = pick_region(rng);
        s.tariff = pick_weighted(rng, kTariffWeights);
        s.activity = std::pow(rng.uniform(), 2.0);  // a few heavy users, a long tail
    }

    const std::int64_t start = days_from_civil(2026, 11, 1) * 86400;
    const std::int64_t span = static_cast<std::int64_t>(options.days) * 86400;
    const double step = static_cast<double>(span) / static_cast<double>(options.rows + 1);
    std::size_t written = 0;
    std::uint64_t next_id = 10'000'000;
    std::vector<std::string> row(13);
    std::vector<std::string> last;

    for (std::size_t i = 0; i < options.rows; ++i) {
        if (options.duplicate_rate > 0 && !last.empty() && rng.chance(options.duplicate_rate)) {
            write_csv_row(out, last);  // mediation re-send: identical record
            ++written;
            continue;
        }
        if (options.malformed_rate > 0 && rng.chance(options.malformed_rate)) {
            out << (rng.chance(0.5) ? "garbled,line\n"
                                    : "1,not-a-time,X,voice,MO,PAYG,"
                                      "London,LDN-1,GB,abc,,1,0\n");
            ++written;
            continue;
        }
        // Base time is monotonic; diurnal shape is applied by rejection-free warping.
        auto t = start + static_cast<std::int64_t>(step * static_cast<double>(i));
        const std::int64_t day = floor_div(t - start, 86400);
        const auto hour = static_cast<std::size_t>(pick_weighted(rng, kHourly));
        t = start + day * 86400 + static_cast<std::int64_t>(hour) * 3600 +
            static_cast<std::int64_t>(rng.below(3600));
        if (rng.chance(options.late_arrival_rate)) {
            t -= static_cast<std::int64_t>(rng.below(3 * 86400));  // arrives days late
            if (t < start) {
                t = start;
            }
        }

        // Heavy users are picked more often (rejection sampling on activity).
        std::size_t si = 0;
        do {
            si = static_cast<std::size_t>(rng.below(subs.size()));
        } while (!rng.chance(0.15 + subs[si].activity));
        const Sub& sub = subs[si];
        const Region& region = kRegions[sub.region];

        const double e = rng.uniform();
        const std::string_view type = e < 0.42   ? "voice"
                                      : e < 0.70 ? "sms"
                                      : e < 0.98 ? "data"
                                                 : "mms";
        const bool roaming = rng.chance(sub.tariff == 3 ? 0.06 : 0.015);
        const std::string_view country = roaming ? kRoaming[rng.below(kRoaming.size())] : "GB";

        row[0] = std::to_string(next_id++);
        row[1] = format_timestamp(t);
        row[2] = padded("SUB", si, 6);
        row[3] = std::string(type);
        row[4] = type == "data" ? "MO" : (rng.chance(0.55) ? "MO" : "MT");
        row[5] = std::string(kTariffs[sub.tariff]);
        row[6] = std::string(region.name);
        // Cell popularity is skewed: low-numbered cells are city-centre sites.
        const auto cell = static_cast<std::uint64_t>(std::pow(rng.uniform(), 2.5) *
                                                     static_cast<double>(region.cells));
        row[7] = padded(std::string(region.prefix) + "-", cell, 4);
        row[8] = std::string(country);

        std::int64_t pence = 0;
        row[9].clear();
        row[10].clear();
        row[12].clear();
        if (type == "voice") {
            // Log-normal-ish call lengths with a long tail; MT calls are free at home.
            const double secs = std::exp(3.6 + 1.1 * (rng.uniform() + rng.uniform() - 1.0) * 2.0);
            const auto d = static_cast<std::int64_t>(std::min(secs, 7200.0)) + 1;
            row[9] = std::to_string(d);
            const bool dropped =
                rng.chance(region.prefix == "SCO" || region.prefix == "WAL" ? 0.025 : 0.011);
            row[12] = dropped ? "1" : "0";
            const std::int64_t per_min = roaming ? 25 : (sub.tariff == 0 ? 15 : 0);
            pence = row[4] == "MO" || roaming ? ((d + 59) / 60) * per_min : 0;
        } else if (type == "data") {
            const double mb = std::exp(rng.uniform() * 6.5) - 0.9;
            char buf[32];
            std::snprintf(buf, sizeof buf, "%.2f", mb);
            row[10] = buf;
            pence = roaming ? static_cast<std::int64_t>(mb * 2.0)
                            : (sub.tariff == 0 ? static_cast<std::int64_t>(mb / 10.0) : 0);
        } else {
            pence = sub.tariff == 0 || roaming ? (type == "mms" ? 40 : 12) : 0;
        }
        row[11] = rng.chance(options.unrated_rate) ? std::string() : std::to_string(pence);
        write_csv_row(out, row);
        last = row;
        ++written;
    }
    return written;
}

}  // namespace cdrq
