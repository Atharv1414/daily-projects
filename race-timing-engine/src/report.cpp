#include "rt/report.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <sstream>
#include <string>
#include <vector>

namespace rt {
namespace {

std::string pad(std::string text, std::size_t width) {
    if (text.size() < width) {
        text.append(width - text.size(), ' ');
    }
    return text;
}

std::string pad_left(const std::string& text, std::size_t width) {
    return text.size() >= width ? text : std::string(width - text.size(), ' ') + text;
}

std::string pace_per_km(Millis duration, double metres) {
    if (duration <= 0 || metres <= 0.0) {
        return "-";
    }
    const double per_km = static_cast<double>(duration) / (metres / 1000.0);
    const auto whole = static_cast<long long>(std::llround(per_km));
    std::array<char, 24> buffer{};
    std::snprintf(buffer.data(), buffer.size(), "%lld:%02lld/km", whole / kMillisPerMinute,
                  (whole % kMillisPerMinute) / kMillisPerSecond);
    return std::string(buffer.data());
}

}  // namespace

std::string render_results(const std::vector<Leaderboard::Placing>& placings, std::size_t limit) {
    std::ostringstream out;
    out << pad_left("pos", 4) << "  " << pad_left("bib", 6) << "  " << pad("name", 22)
        << pad("club", 24) << pad("cat", 6) << pad_left("cat pos", 8) << "  "
        << pad_left("chip", 12) << "  " << pad_left("gun", 12) << "\n";
    const std::size_t rows = std::min(limit, placings.size());
    for (std::size_t index = 0; index < rows; ++index) {
        const Leaderboard::Placing& placing = placings[index];
        out << pad_left(std::to_string(placing.overall), 4) << "  "
            << pad_left(std::to_string(placing.bib), 6) << "  " << pad(placing.name, 22)
            << pad(placing.club.empty() ? "-" : placing.club, 24) << pad(placing.category, 6)
            << pad_left(std::to_string(placing.in_category), 8) << "  "
            << pad_left(format_duration(placing.chip_time), 12) << "  "
            << pad_left(format_duration(placing.gun_time), 12)
            << (placing.provisional ? "  provisional" : "") << "\n";
    }
    return out.str();
}

std::string render_splits(const Course& course, const Entrant& entrant, const Result& result) {
    std::ostringstream out;
    out << "Bib " << entrant.bib << "  " << entrant.name
        << (entrant.club.empty() ? "" : "  (" + entrant.club + ")") << "  " << entrant.category
        << "\n";
    out << "Status: " << to_string(result.status);
    if (result.provisional) {
        out << " (provisional)";
    }
    out << "\n\n";
    out << pad("timing point", 16) << pad_left("time of day", 14) << pad_left("elapsed", 14)
        << pad_left("segment", 14) << pad_left("pace", 12) << "  " << pad("source", 10)
        << pad_left("reads", 6) << "\n";

    const Split* start = result.splits.empty() ? nullptr : &result.splits.front();
    const Split* previous = nullptr;
    double previous_metres = 0.0;
    for (std::size_t index = 0; index < result.splits.size(); ++index) {
        const Split& split = result.splits[index];
        const Mat& mat = course.mats[index];
        out << pad(mat.name, 16);
        if (split.source == SplitSource::Missing) {
            out << pad_left("-", 14) << pad_left("-", 14) << pad_left("-", 14) << pad_left("-", 12)
                << "  " << pad("missing", 10) << pad_left("0", 6) << "\n";
            continue;
        }
        const Millis elapsed = start != nullptr && start->source != SplitSource::Missing
                                   ? split.time_of_day - start->time_of_day
                                   : split.time_of_day - course.gun_time;
        out << pad_left(format_time_of_day(split.time_of_day), 14)
            << pad_left(format_duration(elapsed), 14);
        if (previous != nullptr) {
            const Millis segment = split.time_of_day - previous->time_of_day;
            out << pad_left(format_duration(segment), 14)
                << pad_left(pace_per_km(segment, mat.metres - previous_metres), 12);
        } else {
            out << pad_left("-", 14) << pad_left("-", 12);
        }
        out << "  " << pad(std::string(to_string(split.source)), 10)
            << pad_left(std::to_string(split.reads), 6) << "\n";
        previous = &split;
        previous_metres = mat.metres;
    }

    if (!result.flags.empty()) {
        out << "\nHeld for review:\n";
        for (const ReviewFlag flag : result.flags) {
            out << "  - " << to_string(flag) << "\n";
        }
    }
    if (result.status == ResultStatus::Finished || result.status == ResultStatus::UnderReview) {
        out << "\nChip " << format_duration(result.chip_time) << "   gun "
            << format_duration(result.gun_time) << "   average "
            << pace_per_km(result.chip_time, course.distance_metres()) << "\n";
    }
    return out.str();
}

std::string render_totals(const ResultTotals& totals) {
    std::ostringstream out;
    out << "  official finishers   " << pad_left(std::to_string(totals.finished), 8) << "\n"
        << "  held for review      " << pad_left(std::to_string(totals.under_review), 8) << "\n"
        << "  provisional times    " << pad_left(std::to_string(totals.provisional), 8) << "\n"
        << "  did not finish       " << pad_left(std::to_string(totals.did_not_finish), 8) << "\n"
        << "  did not start        " << pad_left(std::to_string(totals.did_not_start), 8) << "\n"
        << "  splits estimated     " << pad_left(std::to_string(totals.estimated_splits), 8) << "\n"
        << "  splits still missing " << pad_left(std::to_string(totals.missing_splits), 8) << "\n";
    return out.str();
}

std::string render_findings(const std::vector<Finding>& findings, std::size_t limit) {
    std::ostringstream out;
    for (const auto& [flag, count] : flag_counts(findings)) {
        out << "  " << pad_left(std::to_string(count), 6) << "  "
            << pad(std::string(to_string(flag)), 50)
            << (holds_result(flag) ? "result held" : "noted only") << "\n";
    }
    if (findings.empty()) {
        out << "  nothing to answer\n";
        return out.str();
    }
    out << "\n  examples\n";
    const std::size_t rows = std::min(limit, findings.size());
    for (std::size_t index = 0; index < rows; ++index) {
        const Finding& finding = findings[index];
        out << "  bib " << pad_left(std::to_string(finding.bib), 6) << "  "
            << pad(std::string(to_string(finding.flag)), 50) << finding.detail << "\n";
    }
    return out.str();
}

std::string render_team_scores(const std::vector<Leaderboard::TeamScore>& scores,
                               std::size_t limit) {
    std::ostringstream out;
    out << pad_left("pos", 4) << "  " << pad("club", 26) << pad_left("points", 8) << "  places\n";
    const std::size_t rows = std::min(limit, scores.size());
    for (std::size_t index = 0; index < rows; ++index) {
        const Leaderboard::TeamScore& score = scores[index];
        out << pad_left(score.complete ? std::to_string(index + 1) : "-", 4) << "  "
            << pad(score.club, 26) << pad_left(std::to_string(score.points), 8) << "  ";
        for (const std::size_t place : score.places) {
            out << place << " ";
        }
        if (!score.complete) {
            out << " (incomplete team)";
        }
        out << "\n";
    }
    return out.str();
}

}  // namespace rt
