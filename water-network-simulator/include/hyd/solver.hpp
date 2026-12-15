#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "hyd/network.hpp"
#include "hyd/sparse_ldl.hpp"

namespace hyd {

enum class DemandModel {
    Fixed,          ///< customers always draw their full demand, whatever the pressure
    PressureDriven  ///< Wagner: none at min_pressure, rising as a square root to full demand
};

struct SolverOptions {
    DemandModel demand_model = DemandModel::PressureDriven;
    double min_pressure = 0.0;        ///< m, below which a tap runs dry
    double required_pressure = 10.0;  ///< m, at which demand is met in full
    double leak_exponent = 0.5;       ///< 0.5 is an orifice
    double tolerance = 1e-6;          ///< sum |flow change| / sum |flow|
    int max_iterations = 200;
    Ordering ordering = Ordering::MinimumDegree;
};

/// Which way water may move through a link. Full tanks refuse inflow and empty ones outflow.
enum class FlowGate : std::uint8_t { Both, ForwardOnly, ReverseOnly, Shut };

/// What changes from one scenario to the next while the network itself stays the same.
struct Conditions {
    std::vector<double> demand;        ///< m3/s requested at each node
    std::vector<double> leak;          ///< m3/s per m^leak_exponent at each node
    std::vector<double> head;          ///< fixed head of each reservoir and tank
    std::vector<FlowGate> gate;        ///< one per link
    std::vector<char> out_of_service;  ///< nodes inside a shut-off section

    /// Base demands times `demand_factor`, initial tank levels and link states from the model.
    [[nodiscard]] static Conditions from(const Network& network, double demand_factor = 1.0);
    /// Demands from the patterns at a clock time instead of the base values.
    [[nodiscard]] static Conditions at_time(const Network& network, double seconds);
};

enum class PrvState : std::uint8_t { Active, Open, Closed };

struct HydraulicState {
    std::vector<double> head;       ///< m, by node; ground level where supply is cut off
    std::vector<double> flow;       ///< m3/s, by link, positive from -> to
    std::vector<double> delivered;  ///< m3/s that customers actually get
    std::vector<double> leakage;    ///< m3/s
    std::vector<PrvState> prv;      ///< by link; meaningless for other link types
    std::vector<char> cut_off;      ///< nodes with no open route to a source
    int iterations = 0;
    double relative_change = 0.0;
    bool converged = false;

    [[nodiscard]] double pressure(const Network& network, std::size_t node) const {
        return head[node] - network.nodes[node].elevation;
    }
    [[nodiscard]] double total_delivered() const;
    [[nodiscard]] double total_leakage() const;
};

/// Steady-state solver: Newton's method on flows and heads together (Todini and Pilati's global
/// gradient algorithm). Demands and leaks are treated as extra links to the atmosphere, which
/// keeps the matrix symmetric positive definite and Newton stable when pressure collapses.
///
/// An instance holds scratch space, so use one per thread. Copies are cheap: the ordering and
/// symbolic factorisation are not repeated.
class HydraulicSolver {
  public:
    explicit HydraulicSolver(const Network& network, SolverOptions options = {});

    /// `warm_start` is a nearby solution, typically the same network before a burst.
    [[nodiscard]] HydraulicState solve(const Conditions& conditions,
                                       const HydraulicState* warm_start = nullptr);

    /// Largest |inflow - outflow - delivered - leakage| over all junctions, m3/s.
    [[nodiscard]] double worst_imbalance(const HydraulicState& state) const;

    [[nodiscard]] const SparseLdl& matrix() const { return ldl_; }
    [[nodiscard]] const SolverOptions& options() const { return options_; }
    [[nodiscard]] const Network& network() const { return *network_; }

  private:
    struct Loss {
        double head;      // head lost at this flow
        double gradient;  // d(head)/d(flow), always positive
    };
    [[nodiscard]] Loss link_loss(std::size_t link, double flow, FlowGate gate) const;
    [[nodiscard]] Loss demand_loss(double flow, double requested) const;
    [[nodiscard]] Loss leak_loss(double flow, double coefficient) const;
    [[nodiscard]] std::vector<char> find_cut_off(const Conditions& conditions) const;
    [[nodiscard]] bool update_prvs(HydraulicState& state, const Conditions& conditions) const;
    void initial_guess(const Conditions& conditions, const HydraulicState* warm_start,
                       HydraulicState& state) const;

    const Network* network_;
    SolverOptions options_;
    std::vector<std::size_t> row_of_node_;  // kNone for fixed-head nodes
    std::vector<std::size_t> node_of_row_;
    std::vector<std::size_t> edge_of_link_;  // kNone when an end has fixed head
    std::size_t edge_count_ = 0;
    std::vector<double> resistance_;   // friction coefficient on flow^1.852
    std::vector<double> minor_coeff_;  // on flow^2
    std::vector<std::vector<std::size_t>> links_at_;
    std::vector<std::size_t> prvs_;
    SparseLdl ldl_;

    std::vector<double> diagonal_, off_diagonal_, rhs_, excess_;
    std::vector<Loss> loss_;
};

}  // namespace hyd
