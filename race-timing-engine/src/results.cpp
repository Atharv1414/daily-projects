#include "rt/results.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "rt/chain.hpp"
#include "rt/integrity.hpp"

namespace rt {

ResultBuilder::ResultBuilder(const Course& course, const std::vector<Entrant>& entrants,
                             JudgingPolicy policy)
    : course_(&course), entrants_(&entrants), policy_(policy) {}

void ResultBuilder::set_clock_untrusted(MatId mat) {
    if (std::find(untrusted_.begin(), untrusted_.end(), mat) == untrusted_.end()) {
        untrusted_.push_back(mat);
    }
}

std::vector<Result> ResultBuilder::build(
    const std::unordered_map<TagId, std::vector<Split>>& crossings) const {
    std::vector<Result> results;
    results.reserve(entrants_->size());
    for (const Entrant& entrant : *entrants_) {
        const auto it = crossings.find(entrant.tag);
        results.push_back(build_one(entrant, it == crossings.end() ? nullptr : &it->second));
    }
    std::sort(results.begin(), results.end(),
              [](const Result& left, const Result& right) { return left.bib < right.bib; });
    return results;
}

Result ResultBuilder::build_one(const Entrant& entrant, const std::vector<Split>* crossings) const {
    Result result;
    result.tag = entrant.tag;
    result.bib = entrant.bib;
    result.splits.reserve(course_->mats.size());

    // Gather every crossing seen at each mat, then let the chain picker decide which of them is
    // this runner's own race.
    std::vector<std::vector<Split>> candidates(course_->mats.size());
    if (crossings != nullptr) {
        for (std::size_t index = 0; index < course_->mats.size(); ++index) {
            for (const Split& crossing : *crossings) {
                if (crossing.mat == course_->mats[index].id) {
                    candidates[index].push_back(crossing);
                }
            }
        }
    }

    const Chain chain = choose_chain(*course_, candidates);
    for (std::size_t index = 0; index < course_->mats.size(); ++index) {
        Split split;
        split.mat = course_->mats[index].id;
        split.source = SplitSource::Missing;
        const int chosen = chain.chosen[index];
        for (std::size_t option = 0; option < candidates[index].size(); ++option) {
            if (chosen >= 0 && option == static_cast<std::size_t>(chosen)) {
                split = candidates[index][option];
            } else {
                result.duplicates.push_back(candidates[index][option]);
            }
        }
        result.splits.push_back(split);
    }

    if (policy_.estimate_missing_splits) {
        estimate_gaps(result);
    }
    judge(result, entrant);
    return result;
}

void ResultBuilder::estimate_gaps(Result& result) const {
    const std::size_t count = result.splits.size();
    for (std::size_t index = 0; index < count; ++index) {
        if (result.splits[index].source != SplitSource::Missing) {
            continue;
        }
        // Find the nearest measured split on each side. Only an interior gap can be filled: a
        // missing start or finish has nothing to interpolate between, and inventing one would
        // mean inventing the result itself.
        std::size_t before = count;
        std::size_t after = count;
        for (std::size_t back = index; back > 0; --back) {
            if (result.splits[back - 1].source == SplitSource::Measured) {
                before = back - 1;
                break;
            }
        }
        for (std::size_t forward = index + 1; forward < count; ++forward) {
            if (result.splits[forward].source == SplitSource::Measured) {
                after = forward;
                break;
            }
        }
        if (before == count || after == count) {
            continue;
        }

        const double start_metres = course_->mats[before].metres;
        const double end_metres = course_->mats[after].metres;
        const double here_metres = course_->mats[index].metres;
        const double span = end_metres - start_metres;
        if (span <= 0.0) {
            continue;
        }
        const double fraction = (here_metres - start_metres) / span;
        const Millis elapsed = result.splits[after].time_of_day - result.splits[before].time_of_day;
        result.splits[index].time_of_day =
            result.splits[before].time_of_day +
            static_cast<Millis>(std::llround(fraction * static_cast<double>(elapsed)));
        result.splits[index].source = SplitSource::Estimated;
    }
}

void ResultBuilder::judge(Result& result, const Entrant& entrant) const {
    const bool relay = entrant.division == Division::Relay;
    // A relay runner's own race is their leg: it starts and ends at the mats that hand over,
    // not at the start and finish lines. Everything else about judging is the same.
    const Split* start = nullptr;
    const Split* finish = nullptr;
    if (relay) {
        for (const Split& split : result.splits) {
            if (split.source != SplitSource::Measured) {
                continue;
            }
            if (start == nullptr) {
                start = &split;
            }
            finish = &split;
        }
        if (start == finish) {
            finish = nullptr;
        }
    } else {
        start = &result.splits.front();
        finish =
            result.splits.back().source == SplitSource::Measured ? &result.splits.back() : nullptr;
    }

    const bool any_measured =
        std::any_of(result.splits.begin(), result.splits.end(),
                    [](const Split& split) { return split.source == SplitSource::Measured; });
    if (!any_measured) {
        result.status = ResultStatus::DidNotStart;
        return;
    }

    if (finish != nullptr) {
        result.gun_time = finish->time_of_day - course_->gun_time;
        if (start != nullptr && start->source == SplitSource::Measured) {
            result.chip_time = finish->time_of_day - start->time_of_day;
        } else {
            // The start mat missed them in the crowd. Gun time is the only defensible figure,
            // and it is never faster than the truth, so nobody is credited with a time they did
            // not run. It is published as provisional.
            result.chip_time = result.gun_time;
            result.provisional = true;
        }
        result.status = result.gun_time > course_->cut_off ? ResultStatus::DidNotFinish
                                                           : ResultStatus::Finished;
    } else {
        result.status = ResultStatus::DidNotFinish;
    }

    if (std::any_of(result.splits.begin(), result.splits.end(),
                    [](const Split& split) { return split.source == SplitSource::Estimated; })) {
        result.provisional = true;
    }

    for (const Finding& finding : audit(*course_, entrant, result, untrusted_)) {
        if (!result.has_flag(finding.flag)) {
            result.flags.push_back(finding.flag);
        }
    }
    const bool held = std::any_of(result.flags.begin(), result.flags.end(),
                                  [](ReviewFlag flag) { return holds_result(flag); });
    if (held && result.status == ResultStatus::Finished) {
        result.status = ResultStatus::UnderReview;
    }
    if (result.provisional && !policy_.publish_provisional &&
        result.status == ResultStatus::Finished) {
        result.status = ResultStatus::UnderReview;
    }
}

std::vector<ResultBuilder::TeamResult> ResultBuilder::relay_teams(
    const std::vector<Result>& results) const {
    struct LegTimes {
        Millis start = 0;
        Millis finish = 0;
        bool complete = false;
    };
    std::map<std::uint32_t, std::map<std::uint8_t, LegTimes>> legs;
    std::map<std::uint32_t, std::string> clubs;

    for (const Entrant& entrant : *entrants_) {
        if (entrant.division != Division::Relay) {
            continue;
        }
        const auto it = std::find_if(results.begin(), results.end(), [&](const Result& result) {
            return result.tag == entrant.tag;
        });
        if (it == results.end()) {
            continue;
        }
        // A leg runs between the two mats that bracket it, not between the start and finish
        // lines, so the leg's own first and last measured crossings are its race.
        LegTimes times;
        const Split* first = nullptr;
        const Split* last = nullptr;
        for (const Split& split : it->splits) {
            if (split.source != SplitSource::Measured) {
                continue;
            }
            if (first == nullptr) {
                first = &split;
            }
            last = &split;
        }
        times.complete = first != nullptr && last != nullptr && first != last;
        times.start = first != nullptr ? first->time_of_day : 0;
        times.finish = last != nullptr ? last->time_of_day : 0;
        legs[entrant.team][entrant.leg] = times;
        clubs[entrant.team] = entrant.club;
    }

    std::vector<TeamResult> teams;
    teams.reserve(legs.size());
    for (const auto& [team, team_legs] : legs) {
        TeamResult summary;
        summary.team = team;
        summary.club = clubs[team];
        Millis first_start = 0;
        Millis last_finish = 0;
        Millis previous_finish = 0;
        bool first = true;
        for (const auto& [leg, times] : team_legs) {
            (void)leg;
            if (!times.complete) {
                continue;
            }
            ++summary.legs_completed;
            if (first) {
                first_start = times.start;
                first = false;
            } else if (times.start + kMillisPerSecond < previous_finish) {
                // Two runners on the course at once: the next leg started before the handover.
                summary.overlapping_legs = true;
            }
            previous_finish = times.finish;
            last_finish = times.finish;
        }
        summary.complete = summary.legs_completed == team_legs.size() && !first;
        summary.elapsed = summary.complete ? last_finish - first_start : 0;
        teams.push_back(summary);
    }
    std::sort(teams.begin(), teams.end(), [](const TeamResult& left, const TeamResult& right) {
        if (left.complete != right.complete) {
            return left.complete;
        }
        return left.elapsed < right.elapsed;
    });
    return teams;
}

ResultTotals summarise(const std::vector<Result>& results) {
    ResultTotals totals;
    for (const Result& result : results) {
        switch (result.status) {
            case ResultStatus::Finished:
                ++totals.finished;
                break;
            case ResultStatus::UnderReview:
                ++totals.under_review;
                break;
            case ResultStatus::DidNotFinish:
                ++totals.did_not_finish;
                break;
            case ResultStatus::DidNotStart:
                ++totals.did_not_start;
                break;
        }
        if (result.provisional && result.status != ResultStatus::DidNotStart) {
            ++totals.provisional;
        }
        for (const Split& split : result.splits) {
            if (split.source == SplitSource::Estimated) {
                ++totals.estimated_splits;
            } else if (split.source == SplitSource::Missing &&
                       result.status != ResultStatus::DidNotStart) {
                ++totals.missing_splits;
            }
        }
    }
    return totals;
}

}  // namespace rt
