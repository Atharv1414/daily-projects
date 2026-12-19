#include <algorithm>
#include <numeric>
#include <sstream>

#include "tlp/io.hpp"

namespace tlp {

std::string_view to_string(ViolationKind kind) noexcept {
    switch (kind) {
        case ViolationKind::kOutOfBounds:
            return "out-of-bounds";
        case ViolationKind::kOverlap:
            return "overlap";
        case ViolationKind::kBadOrientation:
            return "bad-orientation";
        case ViolationKind::kUnsupported:
            return "unsupported";
        case ViolationKind::kOnFragile:
            return "on-fragile";
        case ViolationKind::kStackOverload:
            return "stack-overload";
        case ViolationKind::kBlocksEarlierDrop:
            return "blocks-earlier-drop";
        case ViolationKind::kStackedOnEarlierDrop:
            return "stacked-on-earlier-drop";
        case ViolationKind::kPayload:
            return "payload";
        case ViolationKind::kAxleOverload:
            return "axle-overload";
    }
    return "?";
}

namespace {

std::string pair_text(const Item& a, const Item& b) { return a.id + " / " + b.id; }

}  // namespace

std::vector<Violation> validate(const std::vector<Item>& items, const TrailerSpec& trailer,
                                const Plan& plan, double min_support) {
    std::vector<Violation> out;
    const auto& ps = plan.placements;
    double weight = 0.0;
    double moment = 0.0;

    for (const Placement& p : ps) {
        const Item& it = items[p.item];
        weight += it.weight_kg;
        moment += it.weight_kg * p.box.centre_x();
        if (!inside(p.box, trailer.internal)) {
            out.push_back({ViolationKind::kOutOfBounds, it.id});
        }
        const auto allowed = orientations(it.upright);
        if (std::find(allowed.begin(), allowed.end(), p.orientation) == allowed.end() ||
            oriented(it.dims, p.orientation) != p.box.size) {
            out.push_back({ViolationKind::kBadOrientation, it.id});
        }
    }

    for (std::size_t i = 0; i < ps.size(); ++i) {
        for (std::size_t j = i + 1; j < ps.size(); ++j) {
            const Box& a = ps[i].box;
            const Box& b = ps[j].box;
            const Item& ia = items[ps[i].item];
            const Item& ib = items[ps[j].item];
            if (intersects(a, b)) {
                out.push_back({ViolationKind::kOverlap, pair_text(ia, ib)});
            }
            if (ia.drop != ib.drop && overlaps_from_doors(a, b)) {
                // The earlier drop must be nearer the doors (higher x) than any later drop
                // it overlaps with when seen from the rear.
                const bool a_earlier = ia.drop < ib.drop;
                const Box& early = a_earlier ? a : b;
                const Box& late = a_earlier ? b : a;
                if (late.min.x >= early.x1()) {
                    out.push_back({ViolationKind::kBlocksEarlierDrop,
                                   pair_text(a_earlier ? ib : ia, a_earlier ? ia : ib)});
                }
            }
        }
    }

    // Support and stack loads, bottom-up, with weight shared by contact area.
    std::vector<std::size_t> by_z(ps.size());
    std::iota(by_z.begin(), by_z.end(), std::size_t{0});
    std::stable_sort(by_z.begin(), by_z.end(), [&](std::size_t a, std::size_t b) {
        return ps[a].box.z1() > ps[b].box.z1();  // top-most first so loads flow downwards
    });
    std::vector<double> carried(ps.size(), 0.0);
    for (const std::size_t i : by_z) {
        const Box& box = ps[i].box;
        const Item& it = items[ps[i].item];
        if (box.min.z == 0) {
            continue;
        }
        Mm supported = 0;
        std::vector<std::pair<std::size_t, Mm>> below;
        for (std::size_t j = 0; j < ps.size(); ++j) {
            if (j == i || ps[j].box.z1() != box.min.z) {
                continue;
            }
            const Mm area = footprint_overlap(box, ps[j].box);
            if (area == 0) {
                continue;
            }
            supported += area;
            below.emplace_back(j, area);
            const Item& under = items[ps[j].item];
            if (under.fragile) {
                out.push_back({ViolationKind::kOnFragile, pair_text(it, under)});
            }
            if (under.drop < it.drop) {
                out.push_back({ViolationKind::kStackedOnEarlierDrop, pair_text(it, under)});
            }
        }
        if (static_cast<double>(supported) <
            min_support * static_cast<double>(box.size.base_area()) - 1e-9) {
            std::ostringstream os;
            os << it.id << " ("
               << 100.0 * static_cast<double>(supported) / static_cast<double>(box.size.base_area())
               << "% supported)";
            out.push_back({ViolationKind::kUnsupported, os.str()});
            continue;
        }
        const double total = it.weight_kg + carried[i];
        for (const auto& [j, area] : below) {
            carried[j] += total * static_cast<double>(area) / static_cast<double>(supported);
        }
    }
    for (std::size_t i = 0; i < ps.size(); ++i) {
        const Item& it = items[ps[i].item];
        if (carried[i] > it.max_top_load_kg + 1e-6) {
            std::ostringstream os;
            os << it.id << " carries " << carried[i] << " kg, rated " << it.max_top_load_kg;
            out.push_back({ViolationKind::kStackOverload, os.str()});
        }
    }

    if (weight > trailer.max_payload_kg + 1e-6) {
        out.push_back({ViolationKind::kPayload, std::to_string(weight) + " kg"});
    }
    const AxleLoads loads = compute_axle_loads(trailer, weight, moment);
    if (!loads.within(trailer.limits)) {
        std::ostringstream os;
        os << "worst axle at " << 100.0 * loads.max_utilisation(trailer.limits) << "% of limit";
        out.push_back({ViolationKind::kAxleOverload, os.str()});
    }
    return out;
}

}  // namespace tlp
