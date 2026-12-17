#pragma once

#include <iosfwd>
#include <span>
#include <string>
#include <vector>

#include "cat/exposure.hpp"
#include "cat/result.hpp"

namespace cat {

/// What the policy pays for one location's ground-up loss in one event.
[[nodiscard]] double apply_policy(double ground_up, const Location& loc) noexcept;

/// A catastrophe excess-of-loss layer: pays occurrence losses above `retention`, up to
/// `limit` per event, with `reinstatements` paid-for refills of the limit per year.
struct Layer {
    std::string name;
    double retention = 0.0;
    double limit = 0.0;
    int reinstatements = 0;
    double rate_on_line = 0.0;        ///< upfront premium as a share of the limit
    double reinstatement_rate = 1.0;  ///< reinstatement premium, share of the upfront one

    [[nodiscard]] double aggregate_limit() const noexcept {
        return limit * static_cast<double>(reinstatements + 1);
    }
    [[nodiscard]] double premium() const noexcept { return limit * rate_on_line; }
};

/// How much of a layer the year has used so far.
struct LayerState {
    double recovered = 0.0;
    double reinstatement_premium = 0.0;
};

/// Recovery from one occurrence, given what the year has used. Updates the state, including
/// the pro-rata reinstatement premium the cedant owes for refilling the limit.
double recover(const Layer& layer, LayerState& state, double occurrence_loss) noexcept;

/// A quota share on the whole book, then the cat XoL tower protecting what is kept.
struct Programme {
    std::string name;
    double quota_share = 0.0;  ///< share ceded proportionally, applied before the XoL
    std::vector<Layer> layers;

    [[nodiscard]] double upfront_premium() const noexcept;
};

/// Reads a programme file, e.g.
///   name Wexmoor Mutual 2027
///   quota_share 0.20
///   layer name=L1 retention=8e6 limit=12e6 reinstatements=1 rol=0.22
/// Layers must not overlap. Errors name the line.
[[nodiscard]] Result<Programme> read_programme(std::istream& in);

/// The programme used when none is given.
[[nodiscard]] Programme default_programme();

}  // namespace cat
