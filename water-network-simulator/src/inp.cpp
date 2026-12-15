#include "hyd/inp.hpp"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cmath>
#include <fstream>
#include <functional>
#include <iomanip>
#include <istream>
#include <locale>
#include <map>
#include <optional>
#include <ostream>
#include <sstream>
#include <stdexcept>
#include <tuple>
#include <unordered_map>
#include <utility>

namespace hyd {

namespace {

constexpr double kLitres = 1000.0;
constexpr double kMillimetres = 1000.0;

class LineError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

std::string upper(std::string text) {
    std::ranges::transform(text, text.begin(), [](char c) {
        return static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    });
    return text;
}

std::vector<std::string> split(const std::string& line) {
    std::istringstream stream(line);
    std::vector<std::string> words;
    for (std::string word; stream >> word;) words.push_back(std::move(word));
    return words;
}

double number(const std::string& text) {
    // strtod-style parsing via a stream: std::from_chars for double is missing in older libc++.
    std::istringstream stream(text);
    stream.imbue(std::locale::classic());
    double value = 0.0;
    if (!(stream >> value) || !stream.eof() || !std::isfinite(value)) {
        throw LineError("'" + text + "' is not a number");
    }
    return value;
}

/// "1:30", "1:30:00" or a plain number of hours.
double clock(const std::string& text) {
    if (text.find(':') == std::string::npos) return number(text) * 3600.0;
    std::istringstream stream(text);
    double seconds = 0.0;
    double unit = 3600.0;
    for (std::string part; std::getline(stream, part, ':'); unit /= 60.0) {
        seconds += number(part) * unit;
    }
    return seconds;
}

class Reader {
  public:
    InpResult read(std::istream& in) {
        std::string raw;
        while (std::getline(in, raw)) {
            ++line_;
            if (!raw.empty() && raw.back() == '\r') raw.pop_back();
            const auto comment = raw.find(';');
            const auto words = split(raw.substr(0, comment));
            if (words.empty() && comment != std::string::npos &&
                raw.compare(comment, 2, ";@") == 0) {
                defer([this, extension = split(raw.substr(comment + 2))] { annotate(extension); });
            }
            if (words.empty()) continue;
            if (words[0].front() == '[') {
                section_ = upper(words[0]);
                if (!handlers().contains(section_) && !harmless(section_)) {
                    result_.warnings.push_back({line_, "section " + section_ + " is ignored"});
                }
                continue;
            }
            const auto handler = handlers().find(section_);
            if (handler == handlers().end()) continue;
            guarded([&] { (this->*handler->second)(words); });
        }
        // Links, controls and annotations can name things defined further down the file.
        for (const auto phase : {Phase::Links, Phase::References}) {
            for (auto& [line, when, action] : deferred_) {
                if (when != phase) continue;
                line_ = line;
                guarded(action);
            }
        }
        line_ = 0;
        if (default_pattern_.empty()) default_pattern_ = "1";
        for (auto& node : result_.network.nodes) resolve_pattern(node);
        if (result_.errors.empty()) {
            for (auto& problem : result_.network.validate()) {
                result_.errors.push_back({0, std::move(problem)});
            }
        }
        return std::move(result_);
    }

  private:
    enum class Phase { Links, References };
    using Handler = void (Reader::*)(const std::vector<std::string>&);

    static const std::map<std::string, Handler>& handlers() {
        static const std::map<std::string, Handler> table{{"[TITLE]", &Reader::title},
                                                          {"[JUNCTIONS]", &Reader::junction},
                                                          {"[RESERVOIRS]", &Reader::reservoir},
                                                          {"[TANKS]", &Reader::tank},
                                                          {"[PIPES]", &Reader::pipe},
                                                          {"[PUMPS]", &Reader::pump},
                                                          {"[VALVES]", &Reader::valve},
                                                          {"[PATTERNS]", &Reader::pattern},
                                                          {"[CURVES]", &Reader::curve},
                                                          {"[EMITTERS]", &Reader::emitter},
                                                          {"[CONTROLS]", &Reader::control},
                                                          {"[STATUS]", &Reader::status},
                                                          {"[TIMES]", &Reader::time},
                                                          {"[OPTIONS]", &Reader::option},
                                                          {"[COORDINATES]", &Reader::coordinate}};
        return table;
    }

    static bool harmless(const std::string& section) {
        return section == "[END]" || section == "[REPORT]" || section == "[VERTICES]" ||
               section == "[LABELS]" || section == "[BACKDROP]" || section == "[TAGS]";
    }

    template <typename Action>
    void guarded(Action&& action) {
        try {
            action();
        } catch (const LineError& e) {
            result_.errors.push_back({line_, e.what()});
        } catch (const std::invalid_argument& e) {
            result_.errors.push_back({line_, e.what()});
        }
    }

    void defer(std::function<void()> action, Phase phase = Phase::References) {
        deferred_.push_back({line_, phase, std::move(action)});
    }

    static void need(const std::vector<std::string>& words, std::size_t count) {
        if (words.size() < count) {
            throw LineError("expected at least " + std::to_string(count) + " fields, found " +
                            std::to_string(words.size()));
        }
    }

    [[nodiscard]] std::size_t node(const std::string& id) const {
        if (const auto found = result_.network.find_node(id)) return *found;
        throw LineError("unknown node '" + id + "'");
    }
    [[nodiscard]] std::size_t link(const std::string& id) const {
        if (const auto found = result_.network.find_link(id)) return *found;
        throw LineError("unknown link '" + id + "'");
    }

    void title(const std::vector<std::string>& w) {
        if (!result_.network.title.empty()) return;
        for (const auto& word : w) {
            result_.network.title += (result_.network.title.empty() ? "" : " ") + word;
        }
    }

    void junction(const std::vector<std::string>& w) {
        need(w, 2);
        Node n{.id = w[0], .elevation = number(w[1])};
        if (w.size() > 2) n.base_demand = number(w[2]) / kLitres;
        const auto index = result_.network.add_node(std::move(n));
        if (w.size() > 3) pattern_of_[index] = w[3];
    }

    void reservoir(const std::vector<std::string>& w) {
        need(w, 2);
        if (w.size() > 2) throw LineError("reservoir head patterns are not supported");
        std::ignore = result_.network.add_node(
            {.id = w[0], .type = NodeType::Reservoir, .elevation = number(w[1])});
    }

    void tank(const std::vector<std::string>& w) {
        need(w, 6);
        std::ignore = result_.network.add_node({.id = w[0],
                                                .type = NodeType::Tank,
                                                .elevation = number(w[1]),
                                                .init_level = number(w[2]),
                                                .min_level = number(w[3]),
                                                .max_level = number(w[4]),
                                                .diameter = number(w[5])});
    }

    void pipe(const std::vector<std::string>& w) {
        need(w, 6);
        Link l{.id = w[0],
               .length = number(w[3]),
               .diameter = number(w[4]) / kMillimetres,
               .roughness = number(w[5])};
        if (w.size() > 6) l.minor_loss = number(w[6]);
        if (w.size() > 7) {
            const auto state = upper(w[7]);
            if (state == "CV") {
                l.type = LinkType::CheckValvePipe;
            } else if (state == "CLOSED") {
                l.status = LinkStatus::Closed;
            } else if (state != "OPEN") {
                throw LineError("pipe status must be OPEN, CLOSED or CV, not '" + w[7] + "'");
            }
        }
        add_link(std::move(l), w[1], w[2]);
    }

    void pump(const std::vector<std::string>& w) {
        need(w, 5);
        if (w.size() > 5 || upper(w[3]) != "HEAD") {
            throw LineError("only constant-speed pumps with a HEAD curve are supported");
        }
        defer(
            [this, w] {
                const auto curve = curves_.find(w[4]);
                if (curve == curves_.end()) throw LineError("unknown curve '" + w[4] + "'");
                if (curve->second.size() != 1) {
                    throw LineError("pump curve '" + w[4] + "' must have exactly one point");
                }
                const auto [flow, head] = curve->second.front();
                Link l{.id = w[0],
                       .type = LinkType::Pump,
                       .curve = PumpCurve::from_design_point(flow / kLitres, head)};
                l.from = node(w[1]);
                l.to = node(w[2]);
                std::ignore = result_.network.add_link(std::move(l));
            },
            Phase::Links);
    }

    void valve(const std::vector<std::string>& w) {
        need(w, 6);
        if (upper(w[4]) != "PRV") throw LineError("only PRV valves are supported");
        Link l{.id = w[0],
               .type = LinkType::PressureReducingValve,
               .diameter = number(w[3]) / kMillimetres,
               .setting = number(w[5])};
        if (w.size() > 6) l.minor_loss = number(w[6]);
        add_link(std::move(l), w[1], w[2]);
    }

    void add_link(Link l, const std::string& from, const std::string& to) {
        defer(
            [this, l = std::move(l), from, to]() mutable {
                l.from = node(from);
                l.to = node(to);
                std::ignore = result_.network.add_link(std::move(l));
            },
            Phase::Links);
    }

    void pattern(const std::vector<std::string>& w) {
        need(w, 2);
        auto [entry, added] = pattern_index_.try_emplace(w[0], result_.network.patterns.size());
        if (added) result_.network.patterns.emplace_back();
        auto& values = result_.network.patterns[entry->second];
        for (std::size_t i = 1; i < w.size(); ++i) values.push_back(number(w[i]));
    }

    void curve(const std::vector<std::string>& w) {
        need(w, 3);
        curves_[w[0]].emplace_back(number(w[1]), number(w[2]));
    }

    void emitter(const std::vector<std::string>& w) {
        need(w, 2);
        const double coefficient = number(w[1]) / kLitres;
        defer([this, id = w[0], coefficient] {
            result_.network.nodes[node(id)].emitter = coefficient;
        });
    }

    void control(const std::vector<std::string>& w) {
        // LINK p OPEN IF NODE t BELOW 2.5
        need(w, 8);
        const auto action = upper(w[2]);
        const auto side = upper(w[6]);
        if (upper(w[0]) != "LINK" || upper(w[3]) != "IF" || upper(w[4]) != "NODE" ||
            (action != "OPEN" && action != "CLOSED") || (side != "ABOVE" && side != "BELOW")) {
            throw LineError("only 'LINK x OPEN|CLOSED IF NODE t ABOVE|BELOW level' is supported");
        }
        LevelControl c{.action = action == "OPEN" ? LinkStatus::Open : LinkStatus::Closed,
                       .when_above = side == "ABOVE",
                       .level = number(w[7])};
        defer([this, c, w]() mutable {
            c.link = link(w[1]);
            c.tank = node(w[5]);
            if (result_.network.nodes[c.tank].type != NodeType::Tank) {
                throw LineError("control refers to '" + w[5] + "', which is not a tank");
            }
            result_.network.controls.push_back(c);
        });
    }

    void status(const std::vector<std::string>& w) {
        need(w, 2);
        const auto state = upper(w[1]);
        if (state != "OPEN" && state != "CLOSED") {
            throw LineError("link status must be OPEN or CLOSED, not '" + w[1] + "'");
        }
        defer([this, id = w[0], state] {
            result_.network.links[link(id)].status =
                state == "OPEN" ? LinkStatus::Open : LinkStatus::Closed;
        });
    }

    void time(const std::vector<std::string>& w) {
        need(w, 2);
        const auto key = upper(w[0]);
        auto& times = result_.network.times;
        if (key == "DURATION") {
            times.duration = clock(w.back());
        } else if (key == "HYDRAULIC") {
            times.hydraulic_step = clock(w.back());
            if (times.hydraulic_step <= 0.0) throw LineError("hydraulic timestep must be positive");
        } else if (key == "PATTERN" && w.size() > 2 && upper(w[1]) == "TIMESTEP") {
            times.pattern_step = clock(w.back());
            if (times.pattern_step <= 0.0) throw LineError("pattern timestep must be positive");
        }
    }

    void option(const std::vector<std::string>& w) {
        need(w, 2);
        const auto key = upper(w[0]);
        const auto value = upper(w[1]);
        if (key == "UNITS" && value != "LPS") {
            throw LineError("units must be LPS, not " + w[1]);
        }
        if (key == "HEADLOSS" && value != "H-W") {
            throw LineError("head loss must be H-W (Hazen-Williams), not " + w[1]);
        }
        if (key == "PATTERN") default_pattern_ = w[1];
    }

    void coordinate(const std::vector<std::string>& w) {
        need(w, 3);
        defer([this, id = w[0], x = number(w[1]), y = number(w[2])] {
            auto& n = result_.network.nodes[node(id)];
            n.x = x;
            n.y = y;
        });
    }

    void annotate(const std::vector<std::string>& w) {
        if (w.size() == 3 && w[0] == "customers") {
            const double count = number(w[2]);
            if (count < 0.0 || count != std::floor(count)) {
                throw LineError("customer count must be a whole number");
            }
            result_.network.nodes[node(w[1])].customers = static_cast<int>(count);
        } else if (w.size() == 3 && w[0] == "valve") {
            const IsolationValve v{link(w[1]), node(w[2])};
            const auto& l = result_.network.links[v.link];
            if (l.from != v.node && l.to != v.node) {
                throw LineError("pipe '" + w[1] + "' does not meet node '" + w[2] + "'");
            }
            result_.network.valves.push_back(v);
        } else {
            throw LineError("annotation must be ';@customers node n' or ';@valve pipe node'");
        }
    }

    void resolve_pattern(Node& n) {
        const auto index = *result_.network.find_node(n.id);
        const auto named = pattern_of_.find(index);
        const auto& id = named == pattern_of_.end() ? default_pattern_ : named->second;
        if (const auto found = pattern_index_.find(id); found != pattern_index_.end()) {
            n.pattern = found->second;
        } else if (named != pattern_of_.end()) {
            result_.errors.push_back({0, "node '" + n.id + "' uses unknown pattern '" + id + "'"});
        }
    }

    struct Deferred {
        std::size_t line;
        Phase phase;
        std::function<void()> action;
    };

    InpResult result_;
    std::size_t line_ = 0;
    std::string section_;
    std::string default_pattern_;
    std::vector<Deferred> deferred_;
    std::unordered_map<std::string, std::size_t> pattern_index_;
    std::unordered_map<std::size_t, std::string> pattern_of_;
    std::unordered_map<std::string, std::vector<std::pair<double, double>>> curves_;
};

}  // namespace

InpResult read_inp(std::istream& in) { return Reader{}.read(in); }

InpResult read_inp_file(const std::string& path) {
    std::ifstream file(path);
    if (!file) {
        InpResult result;
        result.errors.push_back({0, "cannot open '" + path + "'"});
        return result;
    }
    return read_inp(file);
}

void write_inp(std::ostream& out, const Network& net) {
    out.imbue(std::locale::classic());
    out << std::setprecision(10);
    out << "[TITLE]\n" << net.title << "\n\n[JUNCTIONS]\n;id elevation_m demand_lps pattern\n";
    const auto id = [&](std::size_t n) { return net.nodes[n].id; };
    for (const auto& n : net.nodes) {
        if (n.type != NodeType::Junction) continue;
        out << n.id << ' ' << n.elevation << ' ' << n.base_demand * kLitres;
        if (n.pattern != kNone) out << " P" << n.pattern;
        out << '\n';
    }
    out << "\n[RESERVOIRS]\n;id head_m\n";
    for (const auto& n : net.nodes) {
        if (n.type == NodeType::Reservoir) out << n.id << ' ' << n.elevation << '\n';
    }
    out << "\n[TANKS]\n;id bottom_m initial_m min_m max_m diameter_m min_volume\n";
    for (const auto& n : net.nodes) {
        if (n.type != NodeType::Tank) continue;
        out << n.id << ' ' << n.elevation << ' ' << n.init_level << ' ' << n.min_level << ' '
            << n.max_level << ' ' << n.diameter << " 0\n";
    }
    out << "\n[PIPES]\n;id from to length_m diameter_mm roughness minor_loss status\n";
    for (const auto& l : net.links) {
        if (!l.is_pipe()) continue;
        out << l.id << ' ' << id(l.from) << ' ' << id(l.to) << ' ' << l.length << ' '
            << l.diameter * kMillimetres << ' ' << l.roughness << ' ' << l.minor_loss << ' '
            << (l.type == LinkType::CheckValvePipe ? "CV"
                : l.status == LinkStatus::Closed   ? "Closed"
                                                   : "Open")
            << '\n';
    }
    std::ostringstream curves;
    curves.imbue(std::locale::classic());
    curves << std::setprecision(10);
    std::ostringstream states;
    out << "\n[PUMPS]\n;id from to curve\n";
    for (const auto& l : net.links) {
        if (l.type != LinkType::Pump) continue;
        out << l.id << ' ' << id(l.from) << ' ' << id(l.to) << " HEAD C_" << l.id << '\n';
        const double head = l.curve.shutoff * 0.75;
        curves << "C_" << l.id << ' ' << std::sqrt(head / 3.0 / l.curve.coefficient) * kLitres
               << ' ' << head << '\n';
        if (l.status == LinkStatus::Closed) states << l.id << " Closed\n";
    }
    out << "\n[VALVES]\n;id from to diameter_mm type setting_m minor_loss\n";
    for (const auto& l : net.links) {
        if (l.type != LinkType::PressureReducingValve) continue;
        out << l.id << ' ' << id(l.from) << ' ' << id(l.to) << ' ' << l.diameter * kMillimetres
            << " PRV " << l.setting << ' ' << l.minor_loss << '\n';
        if (l.status == LinkStatus::Closed) states << l.id << " Closed\n";
    }
    out << "\n[CURVES]\n;id flow_lps head_m\n" << curves.str() << "\n[STATUS]\n" << states.str();
    out << "\n[EMITTERS]\n;node coefficient_lps_per_m0.5\n";
    for (const auto& n : net.nodes) {
        if (n.emitter > 0.0) out << n.id << ' ' << n.emitter * kLitres << '\n';
    }
    out << "\n[PATTERNS]\n";
    for (std::size_t p = 0; p < net.patterns.size(); ++p) {
        for (std::size_t i = 0; i < net.patterns[p].size(); ++i) {
            if (i % 6 == 0) out << (i == 0 ? "" : "\n") << 'P' << p;
            out << ' ' << net.patterns[p][i];
        }
        out << '\n';
    }
    out << "\n[CONTROLS]\n";
    for (const auto& c : net.controls) {
        out << "LINK " << net.links[c.link].id
            << (c.action == LinkStatus::Open ? " OPEN" : " CLOSED") << " IF NODE " << id(c.tank)
            << (c.when_above ? " ABOVE " : " BELOW ") << c.level << '\n';
    }
    const auto hours = [](double seconds) { return seconds / 3600.0; };
    out << "\n[TIMES]\nDuration " << hours(net.times.duration) << "\nHydraulic Timestep "
        << hours(net.times.hydraulic_step) << "\nPattern Timestep " << hours(net.times.pattern_step)
        << "\nReport Timestep " << hours(net.times.hydraulic_step)
        << "\n\n[OPTIONS]\nUnits LPS\nHeadloss H-W\nAccuracy 0.000001\nTrials 200\n"
        << "Emitter Exponent 0.5\n\n[COORDINATES]\n;node x y\n";
    for (const auto& n : net.nodes) out << n.id << ' ' << n.x << ' ' << n.y << '\n';
    out << "\n;Read by this project, ignored by EPANET\n";
    for (const auto& n : net.nodes) {
        if (n.customers > 0) out << ";@customers " << n.id << ' ' << n.customers << '\n';
    }
    for (const auto& v : net.valves) {
        out << ";@valve " << net.links[v.link].id << ' ' << id(v.node) << '\n';
    }
    out << "\n[END]\n";
}

}  // namespace hyd
