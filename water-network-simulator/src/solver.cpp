#include "hyd/solver.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>
#include <stdexcept>
#include <utility>

namespace hyd {

namespace {

constexpr double kGravity = 9.80665;
constexpr double kHazenWilliams = 10.6668295;  // SI form of EPANET's 4.727 (ft, ft3/s)
constexpr double kFlowExponent = 1.852;
constexpr double kMinGradient = 1e-5;  // keeps 1/gradient finite where the flow is zero
constexpr double kBarrier = 1e8;       // slope used to forbid a direction: 50 m moves 0.0005 L/s
constexpr double kTapBarrier = 1e10;   // stiffer: thousands of taps sit against this one all day
constexpr double kHeadPenalty = 1e8;   // pins the node downstream of an active PRV
constexpr double kHeadTolerance = 1e-4;
constexpr double kFlowTolerance = 1e-7;
constexpr double kNegligibleFlow = 1e-9;  // m3/s over the whole network
constexpr int kUndampedIterations = 40;

std::vector<std::pair<std::size_t, std::size_t>> junction_edges(const Network& network) {
    std::vector<std::size_t> row(network.nodes.size(), kNone);
    std::size_t rows = 0;
    for (std::size_t n = 0; n < network.nodes.size(); ++n) {
        if (!network.nodes[n].fixed_head()) row[n] = rows++;
    }
    std::vector<std::pair<std::size_t, std::size_t>> edges;
    for (const auto& link : network.links) {
        if (row[link.from] != kNone && row[link.to] != kNone) {
            edges.emplace_back(row[link.from], row[link.to]);
        }
    }
    return edges;
}

std::size_t junction_count(const Network& network) {
    return static_cast<std::size_t>(
        std::ranges::count_if(network.nodes, [](const Node& n) { return !n.fixed_head(); }));
}

}  // namespace

Conditions Conditions::from(const Network& network, double demand_factor) {
    Conditions c;
    const auto nodes = network.nodes.size();
    c.demand.assign(nodes, 0.0);
    c.leak.assign(nodes, 0.0);
    c.head.assign(nodes, 0.0);
    c.out_of_service.assign(nodes, 0);
    for (std::size_t n = 0; n < nodes; ++n) {
        const auto& node = network.nodes[n];
        if (node.fixed_head()) {
            c.head[n] = node.elevation + (node.type == NodeType::Tank ? node.init_level : 0.0);
        } else {
            c.demand[n] = node.base_demand * demand_factor;
            c.leak[n] = node.emitter;
        }
    }
    c.gate.reserve(network.links.size());
    for (const auto& link : network.links) {
        c.gate.push_back(link.status == LinkStatus::Closed ? FlowGate::Shut : FlowGate::Both);
    }
    return c;
}

Conditions Conditions::at_time(const Network& network, double seconds) {
    auto c = from(network);
    for (std::size_t n = 0; n < network.nodes.size(); ++n) {
        if (!network.nodes[n].fixed_head()) c.demand[n] = network.demand_at(n, seconds);
    }
    return c;
}

double HydraulicState::total_delivered() const {
    return std::accumulate(delivered.begin(), delivered.end(), 0.0);
}

double HydraulicState::total_leakage() const {
    return std::accumulate(leakage.begin(), leakage.end(), 0.0);
}

HydraulicSolver::HydraulicSolver(const Network& network, SolverOptions options)
    : network_(&network),
      options_(options),
      row_of_node_(network.nodes.size(), kNone),
      edge_of_link_(network.links.size(), kNone),
      links_at_(incidence(network)),
      ldl_(junction_count(network), junction_edges(network), options.ordering) {
    if (const auto problems = network.validate(); !problems.empty()) {
        throw std::invalid_argument("network cannot be solved: " + problems.front());
    }
    if (options.required_pressure <= options.min_pressure) {
        throw std::invalid_argument("required pressure must be above minimum pressure");
    }
    for (std::size_t n = 0; n < network.nodes.size(); ++n) {
        if (network.nodes[n].fixed_head()) continue;
        row_of_node_[n] = node_of_row_.size();
        node_of_row_.push_back(n);
    }
    for (std::size_t l = 0; l < network.links.size(); ++l) {
        const auto& link = network.links[l];
        if (row_of_node_[link.from] != kNone && row_of_node_[link.to] != kNone) {
            edge_of_link_[l] = edge_count_++;
        }
        resistance_.push_back(link.is_pipe() ? kHazenWilliams * link.length /
                                                   (std::pow(link.roughness, kFlowExponent) *
                                                    std::pow(link.diameter, 4.871))
                                             : 0.0);
        minor_coeff_.push_back(link.diameter > 0.0
                                   ? 8.0 * link.minor_loss /
                                         (kGravity * std::numbers::pi * std::numbers::pi *
                                          std::pow(link.diameter, 4.0))
                                   : 0.0);
        if (link.type == LinkType::PressureReducingValve) prvs_.push_back(l);
    }
    diagonal_.resize(node_of_row_.size());
    rhs_.resize(node_of_row_.size());
    off_diagonal_.resize(edge_count_);
    excess_.resize(network.nodes.size());
    loss_.resize(network.links.size());
}

HydraulicSolver::Loss HydraulicSolver::link_loss(std::size_t l, double flow, FlowGate gate) const {
    const auto& link = network_->links[l];
    const bool reverse_blocked = link.type == LinkType::CheckValvePipe ||
                                 link.type == LinkType::Pump || gate == FlowGate::ForwardOnly;
    if (link.type == LinkType::Pump) {
        if (flow < 0.0) return {-link.curve.shutoff + kBarrier * flow, kBarrier};
        if (gate == FlowGate::ReverseOnly) return {kBarrier * flow, kBarrier};
        const double slope = link.curve.coefficient * link.curve.exponent *
                             std::pow(flow, link.curve.exponent - 1.0);
        return {-link.curve.gain(flow), std::max(slope, kMinGradient)};
    }
    if ((flow < 0.0 && reverse_blocked) || (flow > 0.0 && gate == FlowGate::ReverseOnly)) {
        return {kBarrier * flow, kBarrier};
    }
    const double q = std::abs(flow);
    const double friction = resistance_[l] * std::pow(q, kFlowExponent - 1.0);
    const double minor = minor_coeff_[l] * q;
    const double slope = kFlowExponent * friction + 2.0 * minor;
    if (slope < kMinGradient) return {kMinGradient * flow, kMinGradient};
    return {(friction + minor) * flow, slope};
}

HydraulicSolver::Loss HydraulicSolver::demand_loss(double flow, double requested) const {
    const double range = options_.required_pressure - options_.min_pressure;
    if (flow < 0.0) return {options_.min_pressure + kTapBarrier * flow, kTapBarrier};
    if (flow > requested) {
        return {options_.required_pressure + kTapBarrier * (flow - requested), kTapBarrier};
    }
    const double share = flow / requested;
    return {options_.min_pressure + range * share * share,
            std::max(2.0 * range * share / requested, kMinGradient)};
}

HydraulicSolver::Loss HydraulicSolver::leak_loss(double flow, double coefficient) const {
    if (flow < 0.0) return {kBarrier * flow, kBarrier};  // no air or groundwater drawn in
    const double power = 1.0 / options_.leak_exponent;
    const double head = std::pow(flow / coefficient, power);
    const double slope = flow > 0.0 ? power * head / flow : 0.0;
    return {head, std::max(slope, kMinGradient)};
}

std::vector<char> HydraulicSolver::find_cut_off(const Conditions& conditions) const {
    const auto& net = *network_;
    std::vector<char> cut_off(net.nodes.size(), 1);
    std::vector<std::size_t> stack;
    for (std::size_t n = 0; n < net.nodes.size(); ++n) {
        if (net.nodes[n].fixed_head()) {
            cut_off[n] = 0;
            stack.push_back(n);
        }
    }
    while (!stack.empty()) {
        const auto n = stack.back();
        stack.pop_back();
        for (const auto l : links_at_[n]) {
            if (conditions.gate[l] == FlowGate::Shut) continue;
            const auto& link = net.links[l];
            const auto m = link.other(n);
            // Water cannot travel against a pump, a check valve or a PRV to reach m.
            if (link.type != LinkType::Pipe && n == link.to) continue;
            if (cut_off[m] && !conditions.out_of_service[m]) {
                cut_off[m] = 0;
                stack.push_back(m);
            }
        }
    }
    return cut_off;
}

bool HydraulicSolver::update_prvs(HydraulicState& state, const Conditions& conditions) const {
    bool changed = false;
    for (const auto l : prvs_) {
        if (conditions.gate[l] == FlowGate::Shut) continue;
        const auto& link = network_->links[l];
        if (state.cut_off[link.from] || state.cut_off[link.to]) continue;
        const double target = network_->nodes[link.to].elevation + link.setting;
        const double upstream = state.head[link.from];
        const double downstream = state.head[link.to];
        const double flow = state.flow[l];
        auto next = state.prv[l];
        switch (state.prv[l]) {
            case PrvState::Active:
                if (flow < -kFlowTolerance) {
                    next = PrvState::Closed;
                } else if (upstream - minor_coeff_[l] * flow * flow < target - kHeadTolerance) {
                    next = PrvState::Open;
                }
                break;
            case PrvState::Open:
                if (flow < -kFlowTolerance) {
                    next = PrvState::Closed;
                } else if (downstream > target + kHeadTolerance) {
                    next = PrvState::Active;
                }
                break;
            case PrvState::Closed:
                if (upstream > target + kHeadTolerance && downstream < target - kHeadTolerance) {
                    next = PrvState::Active;
                } else if (upstream < target - kHeadTolerance &&
                           upstream > downstream + kHeadTolerance) {
                    next = PrvState::Open;
                }
                break;
        }
        changed |= next != std::exchange(state.prv[l], next);
    }
    return changed;
}

void HydraulicSolver::initial_guess(const Conditions& conditions, const HydraulicState* warm_start,
                                    HydraulicState& state) const {
    const auto& net = *network_;
    if (warm_start != nullptr) {
        state.head = warm_start->head;
        state.flow = warm_start->flow;
        state.delivered = warm_start->delivered;
        state.leakage = warm_start->leakage;
        state.prv = warm_start->prv;
    } else {
        state.head.assign(net.nodes.size(), 0.0);
        state.delivered = conditions.demand;
        state.leakage.assign(net.nodes.size(), 0.0);
        state.prv.assign(net.links.size(), PrvState::Active);
        state.flow.reserve(net.links.size());
        for (const auto& link : net.links) {
            if (link.type == LinkType::Pump) {
                // Design flow of the curve, where its slope is well behaved.
                state.flow.push_back(
                    std::pow(link.curve.shutoff / 4.0 / std::max(link.curve.coefficient, 1e-12),
                             1.0 / link.curve.exponent));
            } else {
                // 0.3 m/s: any plausible non-zero flow will do, Newton converges from far away.
                state.flow.push_back(0.3 * std::numbers::pi * link.diameter * link.diameter / 4.0);
            }
        }
    }
    for (std::size_t n = 0; n < net.nodes.size(); ++n) {
        if (net.nodes[n].fixed_head()) {
            state.head[n] = conditions.head[n];
            state.delivered[n] = state.leakage[n] = 0.0;
        } else if (state.cut_off[n]) {
            state.head[n] = net.nodes[n].elevation;
            state.delivered[n] = state.leakage[n] = 0.0;
        } else {
            state.delivered[n] = conditions.demand[n] <= 0.0
                                     ? conditions.demand[n]
                                     : std::min(state.delivered[n], conditions.demand[n]);
            if (conditions.leak[n] <= 0.0) {
                state.leakage[n] = 0.0;
            } else if (state.leakage[n] <= 0.0) {
                const double p = std::max(state.head[n] - net.nodes[n].elevation, 10.0);
                state.leakage[n] = conditions.leak[n] * std::pow(p, options_.leak_exponent);
            }
        }
    }
}

HydraulicState HydraulicSolver::solve(const Conditions& conditions,
                                      const HydraulicState* warm_start) {
    const auto& net = *network_;
    if (conditions.demand.size() != net.nodes.size() ||
        conditions.gate.size() != net.links.size() || conditions.head.size() != net.nodes.size() ||
        conditions.leak.size() != net.nodes.size() ||
        conditions.out_of_service.size() != net.nodes.size()) {
        throw std::invalid_argument("conditions do not match the network");
    }
    HydraulicState state;
    state.cut_off = find_cut_off(conditions);
    initial_guess(conditions, warm_start, state);

    const auto idle = [&](std::size_t l) {
        const auto& link = net.links[l];
        return conditions.gate[l] == FlowGate::Shut || state.cut_off[link.from] ||
               state.cut_off[link.to];
    };
    const bool pressure_driven = options_.demand_model == DemandModel::PressureDriven;
    const auto elastic = [&](std::size_t n) { return pressure_driven && conditions.demand[n] > 0; };

    double previous_change = std::numeric_limits<double>::infinity();
    double step = 1.0;
    for (state.iterations = 1; state.iterations <= options_.max_iterations; ++state.iterations) {
        std::ranges::fill(diagonal_, 0.0);
        std::ranges::fill(off_diagonal_, 0.0);
        std::ranges::fill(rhs_, 0.0);
        std::ranges::fill(excess_, 0.0);

        for (std::size_t l = 0; l < net.links.size(); ++l) {
            if (idle(l)) {
                state.flow[l] = 0.0;
                continue;
            }
            const auto& link = net.links[l];
            if (link.type == LinkType::PressureReducingValve) {
                if (state.prv[l] == PrvState::Active) continue;  // assembled below
                loss_[l] = state.prv[l] == PrvState::Closed
                               ? Loss{kBarrier * state.flow[l], kBarrier}
                               : link_loss(l, state.flow[l], conditions.gate[l]);
            } else {
                loss_[l] = link_loss(l, state.flow[l], conditions.gate[l]);
            }
            const double conductance = 1.0 / loss_[l].gradient;
            const double carried = state.flow[l] - loss_[l].head * conductance;
            const auto from = row_of_node_[link.from];
            const auto to = row_of_node_[link.to];
            if (from != kNone) {
                diagonal_[from] += conductance;
                rhs_[from] -= carried;
                if (to == kNone) rhs_[from] += conductance * state.head[link.to];
            }
            if (to != kNone) {
                diagonal_[to] += conductance;
                rhs_[to] += carried;
                if (from == kNone) rhs_[to] += conductance * state.head[link.from];
            }
            if (edge_of_link_[l] != kNone) off_diagonal_[edge_of_link_[l]] = -conductance;
            excess_[link.from] -= state.flow[l];
            excess_[link.to] += state.flow[l];
        }

        for (std::size_t r = 0; r < node_of_row_.size(); ++r) {
            const auto n = node_of_row_[r];
            if (state.cut_off[n]) {
                diagonal_[r] = 1.0;
                rhs_[r] = net.nodes[n].elevation;
                continue;
            }
            const double ground = net.nodes[n].elevation;
            const auto to_atmosphere = [&](Loss loss, double flow) {
                const double conductance = 1.0 / loss.gradient;
                diagonal_[r] += conductance;
                rhs_[r] += conductance * (ground + loss.head) - flow;
            };
            if (elastic(n)) {
                to_atmosphere(demand_loss(state.delivered[n], conditions.demand[n]),
                              state.delivered[n]);
            } else {
                rhs_[r] -= conditions.demand[n];
            }
            if (conditions.leak[n] > 0.0) {
                to_atmosphere(leak_loss(state.leakage[n], conditions.leak[n]), state.leakage[n]);
            }
            excess_[n] -= state.delivered[n] + state.leakage[n];
        }

        for (const auto l : prvs_) {
            if (idle(l) || state.prv[l] != PrvState::Active) continue;
            const auto& link = net.links[l];
            // Hold the downstream head and draw what the district needs from the upstream node.
            const auto to = row_of_node_[link.to];
            diagonal_[to] += kHeadPenalty;
            rhs_[to] += kHeadPenalty * (net.nodes[link.to].elevation + link.setting);
            if (const auto from = row_of_node_[link.from]; from != kNone) {
                rhs_[from] -= std::max(-excess_[link.to], 0.0);
            }
        }

        ldl_.factor(diagonal_, off_diagonal_);
        ldl_.solve(rhs_);
        for (std::size_t r = 0; r < node_of_row_.size(); ++r) state.head[node_of_row_[r]] = rhs_[r];

        double change = 0.0;
        double total = 0.0;
        const auto advance = [&](double& flow, Loss loss, double head_difference) {
            const double delta = step * (head_difference - loss.head) / loss.gradient;
            flow += delta;
            change += std::abs(delta);
            total += std::abs(flow);
        };
        std::ranges::fill(excess_, 0.0);
        for (std::size_t l = 0; l < net.links.size(); ++l) {
            const auto& link = net.links[l];
            if (idle(l)) continue;
            if (link.type == LinkType::PressureReducingValve && state.prv[l] == PrvState::Active) {
                continue;
            }
            advance(state.flow[l], loss_[l], state.head[link.from] - state.head[link.to]);
            excess_[link.from] -= state.flow[l];
            excess_[link.to] += state.flow[l];
        }
        for (const auto n : node_of_row_) {
            if (state.cut_off[n]) continue;
            const double pressure = state.head[n] - net.nodes[n].elevation;
            if (elastic(n)) {
                advance(state.delivered[n], demand_loss(state.delivered[n], conditions.demand[n]),
                        pressure);
            } else {
                state.delivered[n] = conditions.demand[n];
            }
            if (conditions.leak[n] > 0.0) {
                advance(state.leakage[n], leak_loss(state.leakage[n], conditions.leak[n]),
                        pressure);
            }
            excess_[n] -= state.delivered[n] + state.leakage[n];
        }
        for (const auto l : prvs_) {
            if (idle(l) || state.prv[l] != PrvState::Active) continue;
            const double needed = -excess_[net.links[l].to];
            change += std::abs(needed - state.flow[l]);
            total += std::abs(needed);
            state.flow[l] = needed;
        }

        const bool valves_moved = update_prvs(state, conditions);
        state.relative_change = total > 0.0 ? change / total : change;
        // The absolute test matters only when almost nothing is flowing, where a tap closing
        // exactly at minimum pressure halves its flow every step and never looks settled.
        if (!valves_moved &&
            (state.relative_change < options_.tolerance || change < kNegligibleFlow)) {
            state.converged = true;
            break;
        }
        // Newton can bounce between two sides of a kink (a tap just reaching full flow, a check
        // valve just shutting). Shorter steps settle it.
        if (state.iterations > kUndampedIterations &&
            state.relative_change > 0.5 * previous_change) {
            step = std::max(0.2, step * 0.8);
        }
        previous_change = state.relative_change;
    }
    state.iterations = std::min(state.iterations, options_.max_iterations);
    return state;
}

double HydraulicSolver::worst_imbalance(const HydraulicState& state) const {
    std::vector<double> balance(network_->nodes.size(), 0.0);
    for (std::size_t l = 0; l < network_->links.size(); ++l) {
        balance[network_->links[l].from] -= state.flow[l];
        balance[network_->links[l].to] += state.flow[l];
    }
    double worst = 0.0;
    for (const auto n : node_of_row_) {
        worst = std::max(worst, std::abs(balance[n] - state.delivered[n] - state.leakage[n]));
    }
    return worst;
}

}  // namespace hyd
