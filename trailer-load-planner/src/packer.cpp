#include "tlp/packer.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <optional>
#include <set>
#include <thread>
#include <tuple>

namespace tlp {

std::string_view to_string(PlacementRule rule) noexcept {
    switch (rule) {
        case PlacementRule::kNoseThenFloor:
            return "nose-then-floor";
        case PlacementRule::kFloorThenNose:
            return "floor-then-nose";
        case PlacementRule::kNoseThenSide:
            return "nose-then-side";
    }
    return "?";
}

namespace {

constexpr double kEps = 1e-6;
using Key = std::array<Mm, 4>;

[[nodiscard]] Key rank(const Box& b, PlacementRule rule) noexcept {
    switch (rule) {
        case PlacementRule::kNoseThenFloor:
            return {b.x1(), b.min.z, b.min.y, b.min.x};
        case PlacementRule::kFloorThenNose:
            return {b.min.z, b.x1(), b.min.y, b.min.x};
        case PlacementRule::kNoseThenSide:
            return {b.x1(), b.min.y, b.min.z, b.min.x};
    }
    return {};
}

struct Support {
    std::size_t placed{0};  // index into the placed list
    double share{0.0};      // share of the new item's weight it carries
};

struct Candidate {
    Box box;
    Orientation orientation{Orientation::kLWH};
    std::vector<Support> supports;
    Key key{};
};

/// The state of one greedy pass: placed boxes, extreme points and who carries whose weight.
class PackState {
  public:
    PackState(const std::vector<Item>& items, const TrailerSpec& trailer,
              const PackOptions& options)
        : items_(items), trailer_(trailer), options_(options) {
        points_.insert(Point{0, 0, 0});
    }

    /// Places the item at the best-ranked feasible extreme point, or explains why it cannot.
    std::optional<std::string> place(std::size_t item_index, PlacementRule rule) {
        const Item& item = items_[item_index];
        if (weight_ + item.weight_kg > trailer_.max_payload_kg + kEps) {
            return "would exceed the trailer payload";
        }
        bool fits_empty = false;
        std::optional<Candidate> best;
        for (const Orientation o : orientations(item.upright)) {
            const Dims d = oriented(item.dims, o);
            if (d.length <= trailer_.internal.length && d.width <= trailer_.internal.width &&
                d.height <= trailer_.internal.height) {
                fits_empty = true;
            } else {
                continue;
            }
            for (const Point& p : points_) {
                Candidate c{Box{p, d}, o, {}, {}};
                c.key = rank(c.box, rule);
                if (best && !(c.key < best->key)) {
                    continue;  // cannot beat the current best; skip the expensive checks
                }
                if (feasible(item, c)) {
                    best = std::move(c);
                }
            }
        }
        if (!best) {
            return fits_empty ? "no feasible position left (space, stacking or drop order)"
                              : "larger than the trailer in every allowed orientation";
        }
        commit(item_index, *best);
        return std::nullopt;
    }

    [[nodiscard]] std::vector<Placement> placements() const { return placed_; }
    [[nodiscard]] double weight() const noexcept { return weight_; }

  private:
    [[nodiscard]] bool feasible(const Item& item, Candidate& c) const {
        const Box& box = c.box;
        if (!inside(box, trailer_.internal)) {
            return false;
        }
        for (const Placement& p : placed_) {
            if (intersects(box, p.box)) {
                return false;
            }
        }
        // Multi-drop rule: rear doors only. A later drop may not stand between an earlier drop
        // and the doors, and an earlier drop may not sit behind (nose-side of) a later one.
        for (const Placement& p : placed_) {
            const int other = items_[p.item].drop;
            if (other == item.drop || !overlaps_from_doors(box, p.box)) {
                continue;
            }
            if (other < item.drop && box.min.x >= p.box.x1()) {
                return false;  // we would block an earlier drop
            }
            if (other > item.drop && p.box.min.x >= box.x1()) {
                return false;  // a later drop already blocks us
            }
        }
        if (box.min.z == 0) {
            return true;  // standing on the floor
        }
        // Support: items whose top face is exactly our base.
        Mm supported = 0;
        for (std::size_t i = 0; i < placed_.size(); ++i) {
            const Placement& p = placed_[i];
            if (p.box.z1() != box.min.z) {
                continue;
            }
            const Mm area = footprint_overlap(box, p.box);
            if (area == 0) {
                continue;
            }
            const Item& below = items_[p.item];
            if (below.fragile || below.max_top_load_kg <= 0.0 || below.drop < item.drop) {
                return false;  // fragile, not stackable, or would bury an earlier drop
            }
            supported += area;
            c.supports.push_back({i, static_cast<double>(area)});
        }
        const auto base = static_cast<double>(box.size.base_area());
        if (static_cast<double>(supported) < options_.min_support * base) {
            return false;
        }
        for (Support& s : c.supports) {
            s.share /= static_cast<double>(supported);
        }
        return stack_load_ok(item.weight_kg, c.supports);
    }

    /// Weight travels down through every supporting item; none may exceed its top-load rating.
    [[nodiscard]] bool stack_load_ok(double weight, const std::vector<Support>& supports) const {
        std::vector<double> extra(placed_.size(), 0.0);
        spread(weight, supports, extra);
        for (std::size_t i = 0; i < placed_.size(); ++i) {
            if (extra[i] > 0.0 &&
                carried_[i] + extra[i] > items_[placed_[i].item].max_top_load_kg + kEps) {
                return false;
            }
        }
        return true;
    }

    void spread(double weight, const std::vector<Support>& supports,
                std::vector<double>& extra) const {
        for (const Support& s : supports) {
            const double part = weight * s.share;
            extra[s.placed] += part;
            spread(part, supported_by_[s.placed], extra);
        }
    }

    void commit(std::size_t item_index, const Candidate& c) {
        std::vector<double> extra(placed_.size(), 0.0);
        spread(items_[item_index].weight_kg, c.supports, extra);
        for (std::size_t i = 0; i < extra.size(); ++i) {
            carried_[i] += extra[i];
        }
        placed_.push_back({item_index, c.box, c.orientation});
        carried_.push_back(0.0);
        supported_by_.push_back(c.supports);
        weight_ += items_[item_index].weight_kg;
        add_points(c.box);
    }

    void add_points(const Box& b) {
        points_.erase(b.min);
        const std::array raw{Point{b.x1(), b.min.y, b.min.z}, Point{b.min.x, b.y1(), b.min.z},
                             Point{b.min.x, b.min.y, b.z1()}};
        for (const Point& p : raw) {
            add_point(p);
            add_point(drop_down(p));
            add_point(slide_left(p));
        }
        add_point(slide_back(raw[2]));
    }

    void add_point(const Point& p) {
        const Dims& t = trailer_.internal;
        if (p.x >= t.length || p.y >= t.width || p.z >= t.height) {
            return;
        }
        for (const Placement& q : placed_) {
            const Box& b = q.box;
            if (p.x >= b.min.x && p.x < b.x1() && p.y >= b.min.y && p.y < b.y1() &&
                p.z >= b.min.z && p.z < b.z1()) {
                return;  // inside a placed box
            }
        }
        points_.insert(p);
    }

    /// Projects a point down onto the highest surface beneath it (or the floor).
    [[nodiscard]] Point drop_down(Point p) const {
        Mm z = 0;
        for (const Placement& q : placed_) {
            const Box& b = q.box;
            if (p.x >= b.min.x && p.x < b.x1() && p.y >= b.min.y && p.y < b.y1() && b.z1() <= p.z) {
                z = std::max(z, b.z1());
            }
        }
        p.z = z;
        return p;
    }

    /// Projects a point towards the left wall (y = 0) until it meets a box.
    [[nodiscard]] Point slide_left(Point p) const {
        Mm y = 0;
        for (const Placement& q : placed_) {
            const Box& b = q.box;
            if (p.x >= b.min.x && p.x < b.x1() && p.z >= b.min.z && p.z < b.z1() && b.y1() <= p.y) {
                y = std::max(y, b.y1());
            }
        }
        p.y = y;
        return p;
    }

    /// Projects a point towards the headboard (x = 0) until it meets a box.
    [[nodiscard]] Point slide_back(Point p) const {
        Mm x = 0;
        for (const Placement& q : placed_) {
            const Box& b = q.box;
            if (p.y >= b.min.y && p.y < b.y1() && p.z >= b.min.z && p.z < b.z1() && b.x1() <= p.x) {
                x = std::max(x, b.x1());
            }
        }
        p.x = x;
        return p;
    }

    const std::vector<Item>& items_;
    const TrailerSpec& trailer_;
    const PackOptions& options_;
    std::set<Point> points_;
    std::vector<Placement> placed_;
    std::vector<double> carried_;                     // weight resting on each placed item
    std::vector<std::vector<Support>> supported_by_;  // what each placed item rests on
    double weight_{0.0};
};

void finish(Plan& plan, const std::vector<Item>& items, const TrailerSpec& trailer,
            const PackOptions& options) {
    double moment = 0.0;
    Mm max_x = 0;
    Mm floor_area = 0;
    for (const Placement& p : plan.placements) {
        const Item& it = items[p.item];
        plan.placed_weight_kg += it.weight_kg;
        plan.placed_volume += p.box.size.volume();
        moment += it.weight_kg * p.box.centre_x();
        max_x = std::max(max_x, p.box.x1());
        if (p.box.min.z == 0) {
            floor_area += p.box.size.base_area();
        }
    }
    const Mm slack = trailer.internal.length - max_x;
    if (options.optimise_shift && !plan.placements.empty()) {
        const ShiftChoice choice = best_shift(trailer, plan.placed_weight_kg, moment, slack);
        plan.shift = choice.shift;
        plan.axles = choice.loads;
        for (Placement& p : plan.placements) {
            p.box.min.x += plan.shift;
        }
    } else {
        plan.axles = compute_axle_loads(trailer, plan.placed_weight_kg, moment);
    }
    plan.axles_ok = plan.axles.within(trailer.limits);
    plan.axle_utilisation = plan.axles.max_utilisation(trailer.limits);
    plan.volume_utilisation =
        static_cast<double>(plan.placed_volume) / static_cast<double>(trailer.internal.volume());
    plan.floor_utilisation =
        static_cast<double>(floor_area) / static_cast<double>(trailer.internal.base_area());
}

}  // namespace

std::vector<std::size_t> base_order(const std::vector<Item>& items) {
    std::vector<std::size_t> order(items.size());
    for (std::size_t i = 0; i < order.size(); ++i) {
        order[i] = i;
    }
    std::stable_sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
        const Item& x = items[a];
        const Item& y = items[b];
        return std::tuple(-x.drop, x.fragile, -x.dims.base_area(), -x.weight_kg, -x.dims.height) <
               std::tuple(-y.drop, y.fragile, -y.dims.base_area(), -y.weight_kg, -y.dims.height);
    });
    return order;
}

Plan pack_once(const std::vector<Item>& items, const TrailerSpec& trailer,
               std::span<const std::size_t> order, PlacementRule rule, const PackOptions& options) {
    PackState state(items, trailer, options);
    Plan plan;
    plan.rule = rule;
    for (const std::size_t index : order) {
        if (auto reason = state.place(index, rule)) {
            plan.unplaced.push_back({index, std::move(*reason)});
        }
    }
    plan.placements = state.placements();
    finish(plan, items, trailer, options);
    return plan;
}

bool better(const Plan& a, const Plan& b) noexcept {
    const auto key = [](const Plan& p) {
        return std::tuple(!p.axles_ok, p.unplaced.size(), -p.placed_volume, p.axle_utilisation,
                          p.restart);
    };
    return key(a) < key(b);
}

namespace {

/// Neighbouring swaps inside a drop group keep the drop order but vary the sequence.
std::vector<std::size_t> perturbed(const std::vector<Item>& items, std::vector<std::size_t> order,
                                   std::uint64_t seed) {
    if (order.size() < 2) {
        return order;
    }
    SplitMix64 rng(seed);
    const std::size_t swaps = order.size();
    for (std::size_t k = 0; k < swaps; ++k) {
        const auto i = static_cast<std::size_t>(rng.below(order.size() - 1));
        if (items[order[i]].drop == items[order[i + 1]].drop) {
            std::swap(order[i], order[i + 1]);
        }
    }
    return order;
}

}  // namespace

Plan plan_load(const std::vector<Item>& items, const TrailerSpec& trailer,
               const PackOptions& options, SearchStats* stats) {
    const auto started = std::chrono::steady_clock::now();
    const std::size_t restarts = std::max<std::size_t>(1, options.restarts);
    std::size_t threads = options.threads;
    if (threads == 0) {
        threads = std::max(1U, std::thread::hardware_concurrency());
    }
    threads = std::min(threads, restarts);

    const std::vector<std::size_t> base = base_order(items);
    constexpr std::array kRules{PlacementRule::kNoseThenFloor, PlacementRule::kFloorThenNose,
                                PlacementRule::kNoseThenSide};
    std::vector<std::optional<Plan>> results(restarts);
    std::atomic<std::size_t> next{0};
    {
        std::vector<std::jthread> workers;
        workers.reserve(threads);
        for (std::size_t t = 0; t < threads; ++t) {
            workers.emplace_back([&] {
                for (;;) {
                    const std::size_t r = next.fetch_add(1, std::memory_order_relaxed);
                    if (r >= restarts) {
                        return;
                    }
                    // Restarts 0-2 try each rule on the unperturbed order.
                    const auto order =
                        r < kRules.size()
                            ? base
                            : perturbed(items, base, options.seed + 0x9E3779B97F4A7C15ULL * r);
                    Plan plan =
                        pack_once(items, trailer, order, kRules[r % kRules.size()], options);
                    plan.restart = r;
                    results[r] = std::move(plan);  // each slot written by exactly one thread
                }
            });
        }
    }  // jthreads join here

    Plan best = std::move(*results.front());
    for (std::size_t r = 1; r < restarts; ++r) {
        if (better(*results[r], best)) {
            best = std::move(*results[r]);
        }
    }
    if (stats != nullptr) {
        stats->restarts = restarts;
        stats->threads = threads;
        stats->elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - started);
    }
    return best;
}

}  // namespace tlp
