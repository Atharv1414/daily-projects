#include "hyd/network.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <stdexcept>
#include <utility>

namespace hyd {

double Node::tank_area() const { return std::numbers::pi * diameter * diameter / 4.0; }

PumpCurve PumpCurve::from_design_point(double flow, double head) {
    if (flow <= 0.0 || head <= 0.0) {
        throw std::invalid_argument("pump design point must have positive flow and head");
    }
    return {.shutoff = 4.0 / 3.0 * head, .coefficient = head / 3.0 / (flow * flow)};
}

double PumpCurve::gain(double flow) const {
    return shutoff - coefficient * std::pow(std::max(flow, 0.0), exponent);
}

std::size_t Network::add_node(Node node) {
    const auto index = nodes.size();
    if (!node_index_.emplace(node.id, index).second) {
        throw std::invalid_argument("duplicate node id '" + node.id + "'");
    }
    nodes.push_back(std::move(node));
    return index;
}

std::size_t Network::add_link(Link link) {
    if (link.from >= nodes.size() || link.to >= nodes.size()) {
        throw std::invalid_argument("link '" + link.id + "' refers to a node that does not exist");
    }
    const auto index = links.size();
    if (!link_index_.emplace(link.id, index).second) {
        throw std::invalid_argument("duplicate link id '" + link.id + "'");
    }
    links.push_back(std::move(link));
    return index;
}

std::optional<std::size_t> Network::find_node(std::string_view id) const {
    const auto found = node_index_.find(std::string{id});
    return found == node_index_.end() ? std::nullopt : std::optional{found->second};
}

std::optional<std::size_t> Network::find_link(std::string_view id) const {
    const auto found = link_index_.find(std::string{id});
    return found == link_index_.end() ? std::nullopt : std::optional{found->second};
}

int Network::total_customers() const {
    int total = 0;
    for (const auto& node : nodes) total += node.customers;
    return total;
}

double Network::pipe_length() const {
    double total = 0.0;
    for (const auto& link : links) {
        if (link.is_pipe()) total += link.length;
    }
    return total;
}

double Network::demand_at(std::size_t node, double seconds) const {
    const auto& n = nodes[node];
    if (n.pattern == kNone || patterns[n.pattern].empty()) return n.base_demand;
    const auto& pattern = patterns[n.pattern];
    const auto period = static_cast<std::size_t>((seconds + 1e-6) / times.pattern_step);
    return n.base_demand * pattern[period % pattern.size()];
}

std::vector<std::string> Network::validate() const {
    std::vector<std::string> problems;
    if (std::ranges::none_of(nodes, &Node::fixed_head)) {
        problems.emplace_back("no reservoir or tank: nothing sets the pressure");
    }
    for (const auto& node : nodes) {
        if (node.type == NodeType::Tank) {
            if (node.diameter <= 0.0) problems.push_back("tank " + node.id + " has no diameter");
            if (node.min_level > node.init_level || node.init_level > node.max_level) {
                problems.push_back("tank " + node.id + " starts outside its level limits");
            }
        }
        if (node.emitter < 0.0) problems.push_back("node " + node.id + " has a negative emitter");
    }
    std::vector<int> prvs_into(nodes.size(), 0);
    for (const auto& link : links) {
        if (link.from == link.to) problems.push_back("link " + link.id + " joins a node to itself");
        if (link.is_pipe() &&
            (link.length <= 0.0 || link.diameter <= 0.0 || link.roughness <= 0.0)) {
            problems.push_back("pipe " + link.id + " needs positive length, diameter, roughness");
        }
        if (link.type == LinkType::PressureReducingValve) {
            if (link.diameter <= 0.0) problems.push_back("valve " + link.id + " has no diameter");
            if (nodes[link.to].fixed_head()) {
                problems.push_back("PRV " + link.id + " cannot discharge into a reservoir or tank");
            } else if (++prvs_into[link.to] == 2) {
                problems.push_back("two PRVs discharge into node " + nodes[link.to].id);
            }
        }
        if (link.type == LinkType::Pump && link.curve.shutoff <= 0.0) {
            problems.push_back("pump " + link.id + " has no head curve");
        }
    }

    // Closed links still count here: a district behind a shut valve is a valid model.
    const auto links_at = incidence(*this);
    std::vector<char> seen(nodes.size(), 0);
    std::vector<std::size_t> stack;
    for (std::size_t n = 0; n < nodes.size(); ++n) {
        if (nodes[n].fixed_head()) {
            seen[n] = 1;
            stack.push_back(n);
        }
    }
    while (!stack.empty()) {
        const auto n = stack.back();
        stack.pop_back();
        for (const auto l : links_at[n]) {
            const auto m = links[l].other(n);
            if (!std::exchange(seen[m], char{1})) stack.push_back(m);
        }
    }
    for (std::size_t n = 0; n < nodes.size(); ++n) {
        if (!seen[n]) problems.push_back("node " + nodes[n].id + " is not connected to any source");
    }
    return problems;
}

std::vector<std::vector<std::size_t>> incidence(const Network& network) {
    std::vector<std::vector<std::size_t>> links_at(network.nodes.size());
    for (std::size_t l = 0; l < network.links.size(); ++l) {
        links_at[network.links[l].from].push_back(l);
        links_at[network.links[l].to].push_back(l);
    }
    return links_at;
}

}  // namespace hyd
