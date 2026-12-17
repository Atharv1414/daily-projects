#include "cat/reinsurance.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <istream>
#include <sstream>

namespace cat {

double apply_policy(double ground_up, const Location& loc) noexcept {
    return std::clamp(ground_up - loc.deductible, 0.0, loc.limit);
}

double recover(const Layer& layer, LayerState& state, double occurrence_loss) noexcept {
    const double per_event = std::clamp(occurrence_loss - layer.retention, 0.0, layer.limit);
    const double remaining = std::max(0.0, layer.aggregate_limit() - state.recovered);
    const double recovery = std::min(per_event, remaining);
    // Only the first `reinstatements` limits' worth of recovery triggers a reinstatement;
    // the last limit is never refilled.
    const double reinstatable = layer.limit * static_cast<double>(layer.reinstatements);
    const double before = std::min(state.recovered, reinstatable);
    const double after = std::min(state.recovered + recovery, reinstatable);
    if (layer.limit > 0.0) {
        state.reinstatement_premium +=
            (after - before) / layer.limit * layer.premium() * layer.reinstatement_rate;
    }
    state.recovered += recovery;
    return recovery;
}

double Programme::upfront_premium() const noexcept {
    double total = 0.0;
    for (const auto& l : layers) total += l.premium();
    return total;
}

namespace {

bool to_double(const std::string& text, double& out) {
    char* end = nullptr;
    out = std::strtod(text.c_str(), &end);
    return !text.empty() && end == text.c_str() + text.size() && std::isfinite(out);
}

}  // namespace

Result<Programme> read_programme(std::istream& in) {
    Programme programme;
    std::string line;
    std::size_t line_no = 0;
    auto fail = [&](const std::string& why) {
        return Error{"programme line " + std::to_string(line_no) + ": " + why};
    };
    while (std::getline(in, line)) {
        ++line_no;
        if (const auto hash = line.find('#'); hash != std::string::npos) line.erase(hash);
        std::istringstream words(line);
        std::string keyword;
        if (!(words >> keyword)) continue;
        if (keyword == "name") {
            std::getline(words >> std::ws, programme.name);
        } else if (keyword == "quota_share") {
            std::string value;
            words >> value;
            if (!to_double(value, programme.quota_share) || programme.quota_share < 0.0 ||
                programme.quota_share >= 1.0) {
                return fail("quota_share must be in [0, 1)");
            }
        } else if (keyword == "layer") {
            Layer layer;
            bool has_retention = false;
            bool has_limit = false;
            std::string pair;
            while (words >> pair) {
                const auto eq = pair.find('=');
                if (eq == std::string::npos) return fail("expected key=value, got '" + pair + "'");
                const std::string key = pair.substr(0, eq);
                const std::string value = pair.substr(eq + 1);
                double number = 0.0;
                if (key == "name") {
                    layer.name = value;
                    continue;
                }
                if (key != "retention" && key != "limit" && key != "reinstatements" &&
                    key != "rol" && key != "reinstatement_rate") {
                    return fail("unknown layer key '" + key + "'");
                }
                if (!to_double(value, number)) return fail("'" + key + "' needs a number");
                if (key == "retention") {
                    layer.retention = number;
                    has_retention = true;
                } else if (key == "limit") {
                    layer.limit = number;
                    has_limit = true;
                } else if (key == "reinstatements") {
                    if (number < 0.0 || number != std::floor(number) || number > 10.0) {
                        return fail("reinstatements must be a whole number from 0 to 10");
                    }
                    layer.reinstatements = static_cast<int>(number);
                } else if (key == "rol") {
                    layer.rate_on_line = number;
                } else {
                    layer.reinstatement_rate = number;
                }
            }
            if (!has_retention || !has_limit) return fail("a layer needs retention and limit");
            if (layer.retention < 0.0 || layer.limit <= 0.0) {
                return fail("retention must be >= 0 and limit > 0");
            }
            if (layer.rate_on_line < 0.0 || layer.rate_on_line > 1.0) {
                return fail("rol must be between 0 and 1");
            }
            if (layer.name.empty()) layer.name = "L" + std::to_string(programme.layers.size() + 1);
            for (const auto& other : programme.layers) {
                const bool overlaps = layer.retention < other.retention + other.limit &&
                                      other.retention < layer.retention + layer.limit;
                if (overlaps) return fail("layer " + layer.name + " overlaps " + other.name);
            }
            programme.layers.push_back(layer);
        } else {
            return fail("unknown keyword '" + keyword + "'");
        }
    }
    std::sort(programme.layers.begin(), programme.layers.end(),
              [](const Layer& a, const Layer& b) { return a.retention < b.retention; });
    return programme;
}

Programme default_programme() {
    Programme p;
    p.name = "Wexmoor Mutual 2027 flood programme";
    p.quota_share = 0.20;
    p.layers = {
        {"L1 20m xs 15m", 15e6, 20e6, 1, 0.14, 1.0},
        {"L2 60m xs 35m", 35e6, 60e6, 1, 0.055, 1.0},
        {"L3 150m xs 95m", 95e6, 150e6, 1, 0.022, 1.0},
        {"L4 100m xs 245m", 245e6, 100e6, 0, 0.011, 1.0},
    };
    return p;
}

}  // namespace cat
