#pragma once

#include <algorithm>
#include <cstddef>
#include <thread>
#include <vector>

#include "sbr/book.hpp"
#include "sbr/linalg.hpp"
#include "sbr/market.hpp"
#include "sbr/pricing.hpp"

namespace sbr {

struct RiskConfig {
    Interpolation interpolation = Interpolation::MonotoneCubic;
    unsigned threads = std::max(1U, std::thread::hardware_concurrency());
};

/// Value and first-order risk of a book. Deltas and vegas are pounds per basis point.
struct RiskReport {
    double value = 0.0;
    std::vector<double> delta;  ///< by quoted swap
    std::vector<double> vega;   ///< by vol grid node

    [[nodiscard]] double total_delta() const;
    [[nodiscard]] double total_vega() const;
};

/// All sensitivities from one forwards and one backwards pass per trade. The answer is the same to
/// the last bit whatever the number of threads.
[[nodiscard]] RiskReport adjoint_risk(const Book& book, const Market& market,
                                      const RiskConfig& config);

/// The usual way, kept as a check: move each input up and down by `bump`, refit, revalue.
[[nodiscard]] RiskReport bumped_risk(const Book& book, const Market& market,
                                     const RiskConfig& config, double bump = 1e-4);

/// Second-order risk, in pounds per basis point squared.
struct Curvature {
    Matrix gamma;  ///< quote by quote
    Matrix vanna;  ///< quote by vol node: how vega changes when rates move
};
/// Central differences of adjoint risk, two runs per quote. Vanna comes free with gamma, because
/// every run returns the vegas too.
[[nodiscard]] Curvature curvature(const Book& book, const Market& market, const RiskConfig& config,
                                  double bump = 1e-4);

/// The value, slope and curvature of a book at one market.
struct Taylor {
    RiskReport first;
    Curvature second;

    [[nodiscard]] double delta_pnl(const MarketMove& move) const;
    [[nodiscard]] double gamma_pnl(const MarketMove& move) const;
    [[nodiscard]] double vega_pnl(const MarketMove& move) const;
    [[nodiscard]] double vanna_pnl(const MarketMove& move) const;
};
[[nodiscard]] Taylor expand(const Book& book, const Market& market, const RiskConfig& config);

/// Notional of each quoted swap to trade so that every delta becomes zero. Positive means pay
/// fixed.
[[nodiscard]] std::vector<double> hedge_notionals(const RiskReport& risk,
                                                  const CalibratedCurve& curve);

/// Where one day's profit came from.
struct PnlExplain {
    double actual = 0.0;
    double cash = 0.0;   ///< included in carry
    double carry = 0.0;  ///< a day passes and the quotes stand still
    double delta = 0.0;
    double gamma = 0.0;
    double vega = 0.0;
    double vanna = 0.0;  ///< rates and vols moving together

    [[nodiscard]] double unexplained() const {
        return actual - carry - delta - gamma - vega - vanna;
    }
};

/// `next` must be the following London business day, with one more SONIA fixing.
[[nodiscard]] PnlExplain explain(const Book& book, const Market& today, const Market& next,
                                 const RiskConfig& config);

struct TailRisk {
    double var_99 = 0.0;  ///< loss exceeded on 1 day in 100, as a positive number
    double es_975 = 0.0;  ///< average loss on the worst 2.5% of days
};

/// Historical simulation: apply every past day's move to today's market.
struct ScenarioResult {
    std::vector<double> full;          ///< refit and revalue
    std::vector<double> delta_only;    ///< first-order estimate, curve and vol
    std::vector<double> second_order;  ///< with gamma and vanna
};
[[nodiscard]] ScenarioResult run_scenarios(const Book& book, const Market& market,
                                           const std::vector<MarketMove>& moves,
                                           const Taylor& taylor, const RiskConfig& config);
[[nodiscard]] TailRisk tail_risk(std::vector<double> pnl);

}  // namespace sbr
