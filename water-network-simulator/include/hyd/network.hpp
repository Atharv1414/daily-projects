#pragma once

#include <cstddef>
#include <limits>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace hyd {

/// Everything inside the library is SI: metres, m3/s, seconds. Only the INP reader and the CLI
/// convert to the units engineers type (L/s, mm).
inline constexpr std::size_t kNone = std::numeric_limits<std::size_t>::max();

enum class NodeType { Junction, Reservoir, Tank };
enum class LinkType { Pipe, CheckValvePipe, Pump, PressureReducingValve };
enum class LinkStatus { Open, Closed };

struct Node {
    std::string id{};
    NodeType type = NodeType::Junction;
    double elevation = 0.0;    ///< ground level (junction), bottom (tank) or fixed head (reservoir)
    double base_demand = 0.0;  ///< average demand, m3/s
    std::size_t pattern = kNone;
    double emitter = 0.0;  ///< background leakage coefficient, m3/s per m^0.5
    int customers = 0;
    double init_level = 0.0;
    double min_level = 0.0;
    double max_level = 0.0;
    double diameter = 0.0;  ///< tank diameter
    double x = 0.0;
    double y = 0.0;

    [[nodiscard]] bool fixed_head() const { return type != NodeType::Junction; }
    [[nodiscard]] double tank_area() const;
};

/// Pump characteristic: head gain = shutoff - coefficient * flow^exponent.
struct PumpCurve {
    double shutoff = 0.0;
    double coefficient = 0.0;
    double exponent = 2.0;

    /// EPANET's one-point rule: shut-off head is 4/3 of design head, run-out flow twice design.
    [[nodiscard]] static PumpCurve from_design_point(double flow, double head);
    [[nodiscard]] double gain(double flow) const;
};

struct Link {
    std::string id{};
    LinkType type = LinkType::Pipe;
    std::size_t from = kNone;
    std::size_t to = kNone;
    double length = 0.0;
    double diameter = 0.0;
    double roughness = 130.0;  ///< Hazen-Williams C
    double minor_loss = 0.0;
    double setting = 0.0;  ///< pressure held downstream of a PRV, m
    PumpCurve curve{};
    LinkStatus status = LinkStatus::Open;

    [[nodiscard]] bool is_pipe() const {
        return type == LinkType::Pipe || type == LinkType::CheckValvePipe;
    }
    [[nodiscard]] std::size_t other(std::size_t node) const { return node == from ? to : from; }
};

/// "Open or close this link when a tank passes a level."
struct LevelControl {
    std::size_t link = kNone;
    LinkStatus action = LinkStatus::Open;
    std::size_t tank = kNone;
    bool when_above = false;
    double level = 0.0;
};

/// A hand-operated valve on `link`, at the end that meets `node`.
struct IsolationValve {
    std::size_t link = kNone;
    std::size_t node = kNone;
};

struct SimulationTimes {
    double duration = 24 * 3600.0;
    double hydraulic_step = 3600.0;
    double pattern_step = 3600.0;
};

struct Network {
    std::string title;
    std::vector<Node> nodes;
    std::vector<Link> links;
    std::vector<std::vector<double>> patterns;
    std::vector<LevelControl> controls;
    std::vector<IsolationValve> valves;
    SimulationTimes times;

    [[nodiscard]] std::size_t add_node(Node node);
    [[nodiscard]] std::size_t add_link(Link link);
    [[nodiscard]] std::optional<std::size_t> find_node(std::string_view id) const;
    [[nodiscard]] std::optional<std::size_t> find_link(std::string_view id) const;
    [[nodiscard]] int total_customers() const;
    [[nodiscard]] double pipe_length() const;
    [[nodiscard]] double demand_at(std::size_t node, double seconds) const;

    /// Structural problems that would make a solve meaningless; empty when the model is usable.
    [[nodiscard]] std::vector<std::string> validate() const;

  private:
    std::unordered_map<std::string, std::size_t> node_index_;
    std::unordered_map<std::string, std::size_t> link_index_;
};

/// links_at[n] lists the links touching node n.
[[nodiscard]] std::vector<std::vector<std::size_t>> incidence(const Network& network);

}  // namespace hyd
