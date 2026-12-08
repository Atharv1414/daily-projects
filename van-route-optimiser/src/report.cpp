#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <limits>
#include <map>
#include <numbers>
#include <sstream>

#include "vro/data.hpp"

namespace vro {

namespace {

std::string fixed(double v, int places) {
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.*f", places, v);
    return buf;
}

std::string escape_xml(const std::string& s) {
    std::string out;
    for (const char c : s) {
        switch (c) {
            case '&':
                out += "&amp;";
                break;
            case '<':
                out += "&lt;";
                break;
            case '>':
                out += "&gt;";
                break;
            case '"':
                out += "&quot;";
                break;
            default:
                out += c;
        }
    }
    return out;
}

// Twelve colours that stay distinct from each other on white, then repeat with a dash pattern.
constexpr std::array<const char*, 12> kPalette{"#1f6fb2", "#d1495b", "#2a9d8f", "#e9a03b",
                                               "#6a4c93", "#3d5a40", "#c25e00", "#00798c",
                                               "#8f2d56", "#52489c", "#4d7c0f", "#a63d40"};

}  // namespace

std::string kpi_summary(const Instance& inst, const Solution& sol) {
    const Kpis k = compute_kpis(inst, sol);
    std::ostringstream out;
    out << "vans used        " << k.vans << " of " << inst.fleet().vans << " (capacity floor "
        << inst.min_vans_by_capacity() << ")\n"
        << "stops served     " << k.served << " of " << inst.customers();
    if (k.unassigned > 0) out << "  (" << k.unassigned << " missed)";
    out << "\n"
        << "parcels          " << k.parcels << "  load factor " << fixed(k.load_factor * 100, 1)
        << "%\n"
        << "distance         " << fixed(k.km, 1) << " km\n"
        << "driving          " << fixed(k.driving_hours, 1) << " h   doorstep "
        << fixed(k.doorstep_hours, 1) << " h   waiting " << fixed(k.waiting_hours, 1) << " h\n"
        << "stops per van    " << fixed(k.stops_per_van, 1) << "\n"
        << "cost of the day  " << format_gbp(k.running_cost) << "  (" << format_gbp(k.cost_per_drop)
        << " per drop)\n"
        << "objective (ex doorstep) " << format_gbp(k.objective) << "\n";
    return out.str();
}

std::string van_manifest(const Instance& inst, const Solution& sol, std::size_t van) {
    std::ostringstream out;
    if (van >= sol.routes.size()) return "no such van\n";
    const auto& route = sol.routes[van];
    const RouteStats s = evaluate_route(inst, route);
    out << "Van " << van + 1 << ": " << route.size() << " stops, " << s.load << " parcels, "
        << fixed(static_cast<double>(s.metres) / 1000.0, 1) << " km, leaves "
        << format_hhmm(s.depart) << ", back " << format_hhmm(s.back) << "\n";
    out << "  #  stop   town                 window        arrive  wait  parcels\n";
    Seconds t = inst.fleet().shift_start;
    int prev = 0;
    int seq = 1;
    for (const int v : route) {
        const Stop& st = inst.stop(v);
        const Seconds arrive = t + inst.travel(prev, v);
        const Seconds start = std::max(arrive, st.ready);
        const Seconds wait = seq == 1 ? 0 : start - arrive;
        char line[160];
        std::snprintf(line, sizeof line, "%3d  %-5s  %-19s  %s-%s   %s  %3dm  %4d\n", seq,
                      st.id.c_str(), st.town.substr(0, 19).c_str(), format_hhmm(st.ready).c_str(),
                      format_hhmm(st.due).c_str(), format_hhmm(seq == 1 ? start : arrive).c_str(),
                      wait / 60, st.demand);
        out << line;
        t = start + st.service;
        prev = v;
        ++seq;
    }
    return out.str();
}

std::string render_svg(const Instance& inst, const Solution& sol, const std::string& title) {
    constexpr double kWidth = 900.0;
    constexpr double kHeight = 720.0;
    constexpr double kPad = 40.0;
    constexpr double kTop = 70.0;
    double min_lat = std::numeric_limits<double>::max();
    double max_lat = std::numeric_limits<double>::lowest();
    double min_lon = min_lat;
    double max_lon = max_lat;
    for (int v = 0; v < inst.nodes(); ++v) {
        min_lat = std::min(min_lat, inst.stop(v).loc.lat);
        max_lat = std::max(max_lat, inst.stop(v).loc.lat);
        min_lon = std::min(min_lon, inst.stop(v).loc.lon);
        max_lon = std::max(max_lon, inst.stop(v).loc.lon);
    }
    // Equirectangular projection with the longitude squeezed by cos(latitude), so a kilometre
    // east looks as long as a kilometre north.
    const double squeeze = std::cos((min_lat + max_lat) / 2.0 * std::numbers::pi / 180.0);
    const double span_x = std::max(1e-6, (max_lon - min_lon) * squeeze);
    const double span_y = std::max(1e-6, max_lat - min_lat);
    const double scale = std::min((kWidth - 2 * kPad) / span_x, (kHeight - kTop - kPad) / span_y);
    auto px = [&](int v) {
        const auto& l = inst.stop(v).loc;
        return std::pair{kPad + (l.lon - min_lon) * squeeze * scale,
                         kTop + (max_lat - l.lat) * scale};
    };

    const Kpis k = compute_kpis(inst, sol);
    std::ostringstream svg;
    svg << "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 " << kWidth << ' ' << kHeight
        << "\" font-family=\"Helvetica, Arial, sans-serif\">\n"
        << "<rect width=\"100%\" height=\"100%\" fill=\"#ffffff\"/>\n"
        << "<text x=\"" << kPad
        << "\" y=\"30\" font-size=\"20\" font-weight=\"bold\" fill=\"#1b1b1b\">"
        << escape_xml(title) << "</text>\n"
        << "<text x=\"" << kPad << "\" y=\"52\" font-size=\"13\" fill=\"#444\">" << k.vans
        << " vans, " << k.served << " stops, " << fixed(k.km, 0) << " km, "
        << escape_xml(format_gbp(k.running_cost)) << " for the day";
    if (k.unassigned > 0) svg << ", " << k.unassigned << " missed";
    svg << "</text>\n";

    for (std::size_t r = 0; r < sol.routes.size(); ++r) {
        const char* colour = kPalette[r % kPalette.size()];
        svg << "<polyline fill=\"none\" stroke=\"" << colour
            << "\" stroke-width=\"1.6\" stroke-linejoin=\"round\" stroke-opacity=\"0.85\"";
        if (r >= kPalette.size()) svg << " stroke-dasharray=\"5 3\"";
        svg << " points=\"";
        auto [x0, y0] = px(0);
        svg << fixed(x0, 1) << ',' << fixed(y0, 1);
        for (const int v : sol.routes[r]) {
            auto [x, y] = px(v);
            svg << ' ' << fixed(x, 1) << ',' << fixed(y, 1);
        }
        svg << ' ' << fixed(x0, 1) << ',' << fixed(y0, 1) << "\"/>\n";
        for (const int v : sol.routes[r]) {
            auto [x, y] = px(v);
            svg << "<circle cx=\"" << fixed(x, 1) << "\" cy=\"" << fixed(y, 1)
                << "\" r=\"2.6\" fill=\"" << colour << "\"/>\n";
        }
    }
    for (const int v : sol.unassigned) {
        auto [x, y] = px(v);
        svg << "<path d=\"M" << fixed(x - 4, 1) << ',' << fixed(y - 4, 1) << "l8,8m0,-8l-8,8\" "
            << "stroke=\"#b00020\" stroke-width=\"2\"/>\n";
    }
    // Town names at the centre of their stops, drawn under nothing important.
    std::map<std::string, std::array<double, 3>> towns;  // x sum, y sum, count
    for (int v = 1; v < inst.nodes(); ++v) {
        if (inst.stop(v).town == "Rural") continue;
        auto [x, y] = px(v);
        auto& t = towns[inst.stop(v).town];
        t[0] += x;
        t[1] += y;
        t[2] += 1.0;
    }
    for (const auto& [name, t] : towns) {
        if (t[2] < 3.0) continue;
        svg << "<text x=\"" << fixed(t[0] / t[2], 1) << "\" y=\"" << fixed(t[1] / t[2] - 14.0, 1)
            << "\" font-size=\"12\" text-anchor=\"middle\" fill=\"#333\" stroke=\"#fff\" "
            << "stroke-width=\"3\" paint-order=\"stroke\">" << escape_xml(name) << "</text>\n";
    }
    auto [dx, dy] = px(0);
    svg << "<rect x=\"" << fixed(dx - 7, 1) << "\" y=\"" << fixed(dy - 7, 1)
        << "\" width=\"14\" height=\"14\" fill=\"#1b1b1b\"/>\n"
        << "<text x=\"" << fixed(dx + 10, 1) << "\" y=\"" << fixed(dy + 4, 1)
        << "\" font-size=\"12\" fill=\"#1b1b1b\">Depot</text>\n"
        << "</svg>\n";
    return svg.str();
}

}  // namespace vro
