#include "hyd/locator.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <limits>
#include <numbers>
#include <numeric>
#include <stdexcept>
#include <utility>

#include "hyd/parallel.hpp"
#include "hyd/simulation.hpp"

namespace hyd {

Matrix cholesky(const Matrix& a) {
    Matrix lower(a.rows, a.rows);
    for (std::size_t i = 0; i < a.rows; ++i) {
        for (std::size_t j = 0; j <= i; ++j) {
            double sum = a(i, j);
            for (std::size_t k = 0; k < j; ++k) sum -= lower(i, k) * lower(j, k);
            if (i == j) {
                if (!(sum > 0.0)) throw std::domain_error("matrix is not positive definite");
                lower(i, i) = std::sqrt(sum);
            } else {
                lower(i, j) = sum / lower(j, j);
            }
        }
    }
    return lower;
}

void forward_substitute(const Matrix& lower, std::span<double> b) {
    for (std::size_t i = 0; i < b.size(); ++i) {
        for (std::size_t k = 0; k < i; ++k) b[i] -= lower(i, k) * b[k];
        b[i] /= lower(i, i);
    }
}

Conditions random_night(const Network& net, const LocatorOptions& options, Rng& rng) {
    auto conditions = Conditions::from(net, options.demand_factor);
    // Log-normal with mean one, so demand stays positive.
    const double sigma = std::sqrt(std::log(1.0 + options.demand_spread * options.demand_spread));
    for (auto& demand : conditions.demand) {
        demand *= std::exp(sigma * rng.normal() - sigma * sigma / 2.0);
    }
    return conditions;
}

SignatureLibrary build_signatures(const HydraulicSolver& solver, std::vector<std::size_t> sites,
                                  LocatorOptions options) {
    const auto& net = solver.network();
    SignatureLibrary library;
    library.options = std::move(options);
    library.sites = std::move(sites);
    const auto& opt = library.options;
    const auto normal = Conditions::from(net, opt.demand_factor);
    auto first = solver;
    const auto usual = first.solve(normal);
    for (const auto n : library.sites) library.usual_head.push_back(usual.head[n]);
    for (std::size_t n = 0; n < net.nodes.size(); ++n) {
        if (!net.nodes[n].fixed_head() && !usual.cut_off[n]) library.candidates.push_back(n);
    }
    const auto sizes = opt.hole_sizes.size();
    if (sizes < 2 || !std::ranges::is_sorted(opt.hole_sizes)) {
        throw std::invalid_argument("hole sizes must be ascending, at least two");
    }
    const auto places = library.candidates.size();
    library.drops.assign(sizes, Matrix(places, library.sites.size()));
    library.noise = Matrix(opt.noise_samples, library.sites.size());
    library.solves = sizes * places + opt.noise_samples;

    std::atomic<std::size_t> unconverged{0};
    const auto record = [&](Matrix& into, std::size_t row, const HydraulicState& state) {
        if (!state.converged) ++unconverged;
        for (std::size_t i = 0; i < library.sites.size(); ++i) {
            into(row, i) = library.usual_head[i] - state.head[library.sites[i]];
        }
    };
    parallel_for(
        library.solves, opt.threads, [&] { return solver; },
        [&](HydraulicSolver& mine, std::size_t job) {
            if (job < sizes * places) {
                auto conditions = normal;
                const auto place = job % places;
                conditions.leak[library.candidates[place]] +=
                    orifice_coefficient(opt.hole_sizes[job / places]);
                record(library.drops[job / places], place, mine.solve(conditions));
            } else {
                const auto sample = job - sizes * places;
                // Seeded per sample, so results do not depend on which thread runs it.
                Rng rng(opt.seed * 1'000'003 + sample);
                record(library.noise, sample, mine.solve(random_night(net, opt, rng)));
            }
        });
    library.unconverged = unconverged;
    return library;
}

namespace {

/// Covariance of the logger readings on an ordinary night.
Matrix reading_covariance(const SignatureLibrary& library, std::span<const std::size_t> loggers,
                          std::vector<double>& mean) {
    const auto k = loggers.size();
    const auto samples = static_cast<double>(library.noise.rows);
    mean.assign(k, 0.0);
    for (std::size_t s = 0; s < library.noise.rows; ++s) {
        for (std::size_t i = 0; i < k; ++i) mean[i] += library.noise(s, loggers[i]) / samples;
    }
    Matrix covariance(k, k);
    for (std::size_t s = 0; s < library.noise.rows; ++s) {
        for (std::size_t i = 0; i < k; ++i) {
            const double di = library.noise(s, loggers[i]) - mean[i];
            for (std::size_t j = 0; j <= i; ++j) {
                covariance(i, j) += di * (library.noise(s, loggers[j]) - mean[j]) / (samples - 1.0);
            }
        }
    }
    for (std::size_t i = 0; i < k; ++i) {
        covariance(i, i) += library.options.logger_noise * library.options.logger_noise;
        for (std::size_t j = 0; j < i; ++j) covariance(j, i) = covariance(i, j);
    }
    return covariance;
}

double log_determinant(const Matrix& a) {
    const auto lower = cholesky(a);
    double sum = 0.0;
    for (std::size_t i = 0; i < a.rows; ++i) sum += 2.0 * std::log(lower(i, i));
    return sum;
}

struct IntervalEvidence {
    double log_weight;  // log of the likelihood averaged over the interval
    double best;        // where in [0, 1] it peaks
};

/// How well a reading fits a burst whose whitened signature lies anywhere on the straight line
/// from `small` to `large`. The likelihood along the line is a Gaussian slice, so the average
/// has a closed form.
IntervalEvidence weigh_interval(std::span<const double> reading, std::span<const double> small,
                                std::span<const double> large, double signature_error) {
    double to_small = 0.0;
    double along = 0.0;
    double length = 0.0;
    double size = 0.0;
    for (std::size_t i = 0; i < reading.size(); ++i) {
        const double u = reading[i] - small[i];
        const double v = large[i] - small[i];
        to_small += u * u;
        along += u * v;
        length += v * v;
        size += large[i] * large[i];
    }
    // The signature's own error grows with the drop. Spread evenly over the loggers it widens the
    // noise (one unit per logger after whitening) by this factor.
    const auto k = static_cast<double>(reading.size());
    const double spread = 1.0 + signature_error * signature_error * size / k;
    to_small /= spread;
    along /= spread;
    length /= spread;
    const double penalty = -k / 2.0 * std::log(spread);

    if (length < 1e-12) return {penalty - to_small / 2.0, 0.5};
    const double peak = along / length;
    const double best = std::clamp(peak, 0.0, 1.0);
    const double scale = std::sqrt(length / 2.0);
    const double nearest = to_small - peak * peak * length;
    double area = std::erf((1.0 - peak) * scale) - std::erf(-peak * scale);
    if (peak < 0.0) area = std::erfc(-peak * scale) - std::erfc((1.0 - peak) * scale);
    if (peak > 1.0) area = std::erfc((peak - 1.0) * scale) - std::erfc(peak * scale);
    if (area <= 0.0) {
        // The peak is so far outside that erfc underflows; use the value at the nearer end.
        const double outside = best - peak;
        return {penalty - (nearest + outside * outside * length) / 2.0 -
                    std::log(std::max(1.0, std::abs(outside) * length)),
                best};
    }
    return {penalty - nearest / 2.0 + std::log(area * std::sqrt(std::numbers::pi) / 2.0 / scale),
            best};
}

double median(std::vector<double> values) {
    if (values.empty()) return 0.0;
    const auto middle = values.begin() + static_cast<std::ptrdiff_t>(values.size() / 2);
    std::ranges::nth_element(values, middle);
    return *middle;
}

}  // namespace

std::vector<std::size_t> place_loggers(const SignatureLibrary& library, std::size_t count) {
    std::vector<std::size_t> sites(library.sites.size());
    std::iota(sites.begin(), sites.end(), std::size_t{0});
    if (count > sites.size()) throw std::invalid_argument("more loggers than places to put them");
    // Covariances over all sites are computed once; each step reads sub-matrices of them.
    std::vector<double> mean;
    const auto noise = reading_covariance(library, sites, mean);
    const auto& drops = library.drops[library.drops.size() / 2];
    Matrix signal(sites.size(), sites.size());
    for (std::size_t c = 0; c < drops.rows; ++c) {
        for (std::size_t i = 0; i < sites.size(); ++i) {
            const double di = drops(c, i);
            if (di == 0.0) continue;
            for (std::size_t j = 0; j < sites.size(); ++j) {
                signal(i, j) += di * drops(c, j) / static_cast<double>(drops.rows);
            }
        }
    }
    std::vector<std::size_t> chosen;
    std::vector<char> used(sites.size(), 0);
    while (chosen.size() < count) {
        double best_gain = -std::numeric_limits<double>::infinity();
        std::size_t best = kNone;
        chosen.push_back(0);
        for (std::size_t s = 0; s < sites.size(); ++s) {
            if (used[s]) continue;
            chosen.back() = s;
            const auto k = chosen.size();
            Matrix quiet(k, k);
            Matrix loud(k, k);
            for (std::size_t i = 0; i < k; ++i) {
                for (std::size_t j = 0; j < k; ++j) {
                    quiet(i, j) = noise(chosen[i], chosen[j]);
                    loud(i, j) = quiet(i, j) + signal(chosen[i], chosen[j]);
                }
            }
            const double gain = log_determinant(loud) - log_determinant(quiet);
            if (gain > best_gain) {
                best_gain = gain;
                best = s;
            }
        }
        chosen.back() = best;
        used[best] = 1;
    }
    return chosen;
}

BurstLocator::BurstLocator(const SignatureLibrary& library, std::vector<std::size_t> loggers)
    : library_(&library), loggers_(std::move(loggers)) {
    if (loggers_.empty()) throw std::invalid_argument("at least one logger is needed");
    noise_factor_ = cholesky(reading_covariance(library, loggers_, mean_));
    const auto k = loggers_.size();
    std::vector<double> row(k);
    for (const auto& drops : library.drops) {
        Matrix whitened(drops.rows, k);
        for (std::size_t c = 0; c < drops.rows; ++c) {
            for (std::size_t i = 0; i < k; ++i) row[i] = drops(c, loggers_[i]);
            forward_substitute(noise_factor_, row);
            for (std::size_t i = 0; i < k; ++i) whitened(c, i) = row[i];
        }
        signatures_.push_back(std::move(whitened));
    }
    // Set the alarm from simulated ordinary nights rather than a chi-squared table: pressures are
    // not exactly Gaussian.
    Rng rng(library.options.seed ^ 0xA1A2ULL);
    std::vector<double> scores;
    for (std::size_t s = 0; s < library.noise.rows; ++s) {
        for (std::size_t i = 0; i < k; ++i) {
            row[i] = library.noise(s, loggers_[i]) + library.options.logger_noise * rng.normal() -
                     mean_[i];
        }
        forward_substitute(noise_factor_, row);
        scores.push_back(std::inner_product(row.begin(), row.end(), row.begin(), 0.0));
    }
    std::ranges::sort(scores);
    alarm_level_ = scores[scores.size() * 99 / 100];
}

Location BurstLocator::locate(std::span<const double> drop) const {
    const auto k = loggers_.size();
    if (drop.size() != k) throw std::invalid_argument("one reading per logger is needed");
    std::vector<double> reading(drop.begin(), drop.end());
    for (std::size_t i = 0; i < k; ++i) reading[i] -= mean_[i];
    forward_substitute(noise_factor_, reading);

    Location found;
    found.anomaly = std::inner_product(reading.begin(), reading.end(), reading.begin(), 0.0);
    found.detected = found.anomaly > alarm_level_;

    // Every junction and every hole size between the smallest and largest simulated is equally
    // likely beforehand. Holes come in any size, so treating the simulated sizes as the only
    // possibilities would make the answer far too sure of itself.
    const auto places = library_->candidates.size();
    const auto& sizes = library_->options.hole_sizes;
    Matrix log_weight(places, sizes.size() - 1);
    Matrix likely_size(places, sizes.size() - 1);
    double peak = -std::numeric_limits<double>::infinity();
    for (std::size_t h = 0; h + 1 < sizes.size(); ++h) {
        for (std::size_t c = 0; c < places; ++c) {
            const auto evidence =
                weigh_interval(reading, signatures_[h].row(c), signatures_[h + 1].row(c),
                               library_->options.signature_error);
            log_weight(c, h) = evidence.log_weight + std::log(sizes[h + 1] - sizes[h]);
            likely_size(c, h) = sizes[h] + evidence.best * (sizes[h + 1] - sizes[h]);
            peak = std::max(peak, log_weight(c, h));
        }
    }
    found.probability.assign(places, 0.0);
    double total = 0.0;
    for (std::size_t c = 0; c < places; ++c) {
        for (std::size_t h = 0; h + 1 < sizes.size(); ++h) {
            const double weight = std::exp(log_weight(c, h) - peak);
            found.probability[c] += weight;
            found.hole_size += weight * likely_size(c, h);
            total += weight;
        }
    }
    found.hole_size /= total;
    for (auto& p : found.probability) p /= total;

    std::vector<std::size_t> order(places);
    std::iota(order.begin(), order.end(), std::size_t{0});
    std::ranges::stable_sort(order, [&](std::size_t a, std::size_t b) {
        return found.probability[a] > found.probability[b];
    });
    found.best = library_->candidates[order.front()];
    double held = 0.0;
    for (const auto c : order) {
        found.search_area.push_back(library_->candidates[c]);
        held += found.probability[c];
        if (held >= 0.9) break;
    }
    return found;
}

TrialSummary run_trials(const HydraulicSolver& solver, const SignatureLibrary& library,
                        const BurstLocator& locator, std::size_t trials, std::uint64_t seed) {
    const auto& net = solver.network();
    const auto& loggers = locator.loggers();
    const auto& sizes = library.options.hole_sizes;
    struct Outcome {
        bool detected = false;
        bool covered = false;
        double error = 0.0, baseline = 0.0, search_km = 0.0;
    };
    std::vector<Outcome> outcomes(trials);
    const auto apart = [&](std::size_t a, std::size_t b) {
        return std::hypot(net.nodes[a].x - net.nodes[b].x, net.nodes[a].y - net.nodes[b].y);
    };
    parallel_for(
        trials, library.options.threads, [&] { return solver; },
        [&](HydraulicSolver& mine, std::size_t t) {
            Rng rng(seed * 7'919 + t);
            auto conditions = random_night(net, library.options, rng);
            const auto truth = library.candidates[rng.below(library.candidates.size())];
            conditions.leak[truth] += orifice_coefficient(rng.uniform(sizes.front(), sizes.back()));
            const auto state = mine.solve(conditions);
            std::vector<double> drop;
            for (const auto i : loggers) {
                drop.push_back(library.usual_head[i] - state.head[library.sites[i]] +
                               library.options.logger_noise * rng.normal());
            }
            const auto found = locator.locate(drop);
            auto& o = outcomes[t];
            o.detected = found.detected;
            if (!found.detected) return;
            o.covered = std::ranges::find(found.search_area, truth) != found.search_area.end();
            o.error = apart(found.best, truth);
            const auto loudest = std::ranges::max_element(drop) - drop.begin();
            o.baseline = apart(library.sites[loggers[static_cast<std::size_t>(loudest)]], truth);
            std::vector<char> inside(net.nodes.size(), 0);
            for (const auto n : found.search_area) inside[n] = 1;
            for (const auto& link : net.links) {
                if (!link.is_pipe()) continue;
                // Half of each pipe belongs to the junction at each end.
                o.search_km += link.length * (inside[link.from] + inside[link.to]) / 2000.0;
            }
        });

    TrialSummary summary{.trials = trials};
    std::vector<double> errors, baselines, searches;
    double covered = 0.0;
    for (const auto& o : outcomes) {
        if (!o.detected) continue;
        covered += o.covered ? 1.0 : 0.0;
        errors.push_back(o.error);
        baselines.push_back(o.baseline);
        searches.push_back(o.search_km);
    }
    const auto detected = static_cast<double>(errors.size());
    summary.detected = detected / static_cast<double>(std::max<std::size_t>(trials, 1));
    summary.covered = detected > 0.0 ? covered / detected : 0.0;
    summary.median_error = median(std::move(errors));
    summary.median_baseline = median(std::move(baselines));
    summary.median_search_km = median(std::move(searches));
    return summary;
}

}  // namespace hyd
