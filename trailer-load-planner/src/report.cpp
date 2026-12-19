#include <algorithm>
#include <array>
#include <iomanip>
#include <map>
#include <sstream>

#include "tlp/io.hpp"

namespace tlp {

namespace {

constexpr std::array<const char*, 8> kDropColours{"#2f6db5", "#d9822b", "#3a9a6a", "#b5445c",
                                                  "#7b5cb8", "#8a7a2e", "#2a8f9c", "#6b6b6b"};

const char* colour(int drop) {
    return kDropColours[static_cast<std::size_t>(drop - 1) % kDropColours.size()];
}

std::string pct(double v) {
    std::ostringstream os;
    os << std::fixed << std::setprecision(1) << 100.0 * v << '%';
    return os.str();
}

std::string kg(double v) {
    std::ostringstream os;
    os << std::fixed << std::setprecision(0) << v << " kg";
    return os.str();
}

void axle_row(std::ostringstream& os, const char* name, double load, double limit) {
    os << "  " << std::left << std::setw(26) << name << std::right << std::setw(10) << kg(load)
       << "  of " << std::setw(9) << kg(limit) << "  " << std::setw(6) << pct(load / limit)
       << (load > limit + 1e-6 ? "  OVER" : "") << '\n';
}

}  // namespace

std::string text_report(const std::vector<Item>& items, const TrailerSpec& trailer,
                        const Plan& plan) {
    std::ostringstream os;
    os << "Trailer: " << trailer.description << '\n';
    os << "Search:  restart " << plan.restart << " won, rule " << to_string(plan.rule) << "\n\n";
    os << "Loaded " << plan.placements.size() << " of " << items.size() << " units, "
       << kg(plan.placed_weight_kg) << " of " << kg(trailer.max_payload_kg) << " payload\n";
    os << "Volume used " << pct(plan.volume_utilisation) << ", floor used "
       << pct(plan.floor_utilisation) << '\n';
    os << "Load slid " << plan.shift << " mm towards the doors to balance the axles"
       << (plan.shift > 0 ? " (restrain the headboard gap)" : "") << "\n\n";

    std::map<int, std::pair<std::size_t, double>> per_drop;
    for (const Placement& p : plan.placements) {
        auto& d = per_drop[items[p.item].drop];
        ++d.first;
        d.second += items[p.item].weight_kg;
    }
    os << "Drop  units   weight     nearest the doors\n";
    for (const auto& [drop, stats] : per_drop) {
        Mm rear = 0;
        for (const Placement& p : plan.placements) {
            if (items[p.item].drop == drop) {
                rear = std::max(rear, p.box.x1());
            }
        }
        os << std::setw(4) << drop << std::setw(7) << stats.first << std::setw(11)
           << kg(stats.second) << "     " << rear << " mm\n";
    }

    const AxleLoads& a = plan.axles;
    os << "\nAxle loads (cargo centre of mass " << std::fixed << std::setprecision(0)
       << a.cargo_com_x << " mm from the headboard)\n";
    axle_row(os, "Tractor steer axle", a.steer_kg, trailer.limits.steer_kg);
    axle_row(os, "Tractor drive + mid-lift", a.drive_kg, trailer.limits.drive_kg);
    axle_row(os, "Trailer tri-axle", a.trailer_group_kg, trailer.limits.trailer_group_kg);
    axle_row(os, "Gross vehicle", a.gross_kg, trailer.limits.gross_kg);
    os << "Axles " << (plan.axles_ok ? "within limits" : "OVER A LIMIT: do not dispatch") << '\n';

    if (!plan.unplaced.empty()) {
        os << "\nLeft behind (" << plan.unplaced.size() << "):\n";
        for (const Unplaced& u : plan.unplaced) {
            os << "  " << items[u.item].id << " (drop " << items[u.item].drop << "): " << u.reason
               << '\n';
        }
    }
    return os.str();
}

std::string plan_csv(const std::vector<Item>& items, const Plan& plan) {
    std::ostringstream os;
    os << "seq,item_id,sku,drop,x_mm,y_mm,z_mm,length_mm,width_mm,height_mm,orientation,"
          "weight_kg\n";
    std::size_t seq = 0;
    for (const Placement& p : plan.placements) {
        const Item& it = items[p.item];
        os << ++seq << ',' << it.id << ',' << it.sku << ',' << it.drop << ',' << p.box.min.x << ','
           << p.box.min.y << ',' << p.box.min.z << ',' << p.box.size.length << ','
           << p.box.size.width << ',' << p.box.size.height << ',' << to_string(p.orientation) << ','
           << it.weight_kg << '\n';
    }
    return os.str();
}

std::string plan_svg(const std::vector<Item>& items, const TrailerSpec& trailer, const Plan& plan) {
    constexpr double kScale = 0.05;  // 1 px = 20 mm
    constexpr double kPad = 30.0;
    const double len = static_cast<double>(trailer.internal.length) * kScale;
    const double wid = static_cast<double>(trailer.internal.width) * kScale;
    const double hgt = static_cast<double>(trailer.internal.height) * kScale;
    const double top_y = kPad + 18.0;
    const double side_y = top_y + wid + 50.0;
    const double bars_y = side_y + hgt + 50.0;
    const double width = len + 2 * kPad;
    const double height = bars_y + 4 * 22.0 + 40.0;

    std::ostringstream os;
    os << std::fixed << std::setprecision(1);
    os << "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 " << width << ' ' << height
       << "\" font-family=\"Helvetica, Arial, sans-serif\" font-size=\"12\">\n";
    os << "<rect width=\"100%\" height=\"100%\" fill=\"#fbfbf8\"/>\n";
    os << "<text x=\"" << kPad << "\" y=\"" << top_y - 6 << "\">Top view (headboard left, doors "
       << "right)</text>\n";
    os << "<text x=\"" << kPad << "\" y=\"" << side_y - 6 << "\">Side view</text>\n";

    const auto frame = [&](double y, double h) {
        os << "<rect x=\"" << kPad << "\" y=\"" << y << "\" width=\"" << len << "\" height=\"" << h
           << "\" fill=\"none\" stroke=\"#222\" stroke-width=\"1.5\"/>\n";
    };
    frame(top_y, wid);
    frame(side_y, hgt);

    // Draw low items first so that higher ones overlay them in the top view.
    std::vector<const Placement*> sorted;
    for (const Placement& p : plan.placements) {
        sorted.push_back(&p);
    }
    std::stable_sort(sorted.begin(), sorted.end(), [](const Placement* a, const Placement* b) {
        return a->box.min.z < b->box.min.z;
    });
    for (const Placement* p : sorted) {
        const Item& it = items[p->item];
        const Box& b = p->box;
        const double x = kPad + static_cast<double>(b.min.x) * kScale;
        const double l = static_cast<double>(b.size.length) * kScale;
        os << "<rect x=\"" << x << "\" y=\"" << top_y + static_cast<double>(b.min.y) * kScale
           << "\" width=\"" << l << "\" height=\"" << static_cast<double>(b.size.width) * kScale
           << "\" fill=\"" << colour(it.drop) << "\" fill-opacity=\"0.55\" stroke=\"#fff\"><title>"
           << it.id << "</title></rect>\n";
        os << "<rect x=\"" << x << "\" y=\"" << side_y + hgt - static_cast<double>(b.z1()) * kScale
           << "\" width=\"" << l << "\" height=\"" << static_cast<double>(b.size.height) * kScale
           << "\" fill=\"" << colour(it.drop) << "\" fill-opacity=\"0.7\" stroke=\"#fff\"><title>"
           << it.id << "</title></rect>\n";
    }

    const AxleLoads& a = plan.axles;
    const std::array<std::pair<const char*, double>, 4> bars{
        std::pair{"Steer", a.steer_kg / trailer.limits.steer_kg},
        std::pair{"Drive + mid-lift", a.drive_kg / trailer.limits.drive_kg},
        std::pair{"Trailer tri-axle", a.trailer_group_kg / trailer.limits.trailer_group_kg},
        std::pair{"Gross", a.gross_kg / trailer.limits.gross_kg}};
    const double bar_x = kPad + 120.0;
    const double bar_w = len - 200.0;
    for (std::size_t i = 0; i < bars.size(); ++i) {
        const double y = bars_y + static_cast<double>(i) * 22.0;
        const double r = std::clamp(bars[i].second, 0.0, 1.2);
        os << "<text x=\"" << kPad << "\" y=\"" << y + 12 << "\">" << bars[i].first << "</text>\n";
        os << "<rect x=\"" << bar_x << "\" y=\"" << y << "\" width=\"" << bar_w
           << "\" height=\"14\" fill=\"#e6e6e0\"/>\n";
        os << "<rect x=\"" << bar_x << "\" y=\"" << y << "\" width=\"" << bar_w * r / 1.2
           << "\" height=\"14\" fill=\"" << (bars[i].second > 1.0 ? "#c0392b" : "#2f6db5")
           << "\"/>\n";
        os << "<line x1=\"" << bar_x + bar_w / 1.2 << "\" y1=\"" << y - 2 << "\" x2=\""
           << bar_x + bar_w / 1.2 << "\" y2=\"" << y + 16 << "\" stroke=\"#222\"/>\n";
        os << "<text x=\"" << bar_x + bar_w + 8 << "\" y=\"" << y + 12 << "\">"
           << pct(bars[i].second) << "</text>\n";
    }
    double legend_x = kPad;
    std::map<int, bool> drops;
    for (const Placement& p : plan.placements) {
        drops[items[p.item].drop] = true;
    }
    for (const auto& [drop, unused] : drops) {
        (void)unused;
        os << "<rect x=\"" << legend_x << "\" y=\"" << height - 24 << "\" width=\"12\" "
           << "height=\"12\" fill=\"" << colour(drop) << "\"/>\n";
        os << "<text x=\"" << legend_x + 16 << "\" y=\"" << height - 14 << "\">Drop " << drop
           << "</text>\n";
        legend_x += 80.0;
    }
    os << "</svg>\n";
    return os.str();
}

}  // namespace tlp
