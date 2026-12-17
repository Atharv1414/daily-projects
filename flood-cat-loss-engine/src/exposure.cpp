#include "cat/exposure.hpp"

#include <charconv>
#include <cmath>
#include <cstdlib>
#include <istream>
#include <ostream>
#include <string>
#include <system_error>

namespace cat {

std::string_view to_string(Construction c) noexcept {
    switch (c) {
        case Construction::Masonry:
            return "masonry";
        case Construction::Timber:
            return "timber";
        case Construction::Modern:
            return "modern";
        case Construction::Steel:
            return "steel";
    }
    return "unknown";
}

std::string_view to_string(Occupancy o) noexcept {
    return o == Occupancy::Residential ? "residential" : "commercial";
}

double Portfolio::total_sum_insured() const noexcept {
    double total = 0.0;
    for (const auto& loc : locations) total += loc.buildings_si + loc.contents_si;
    return total;
}

std::string validate(const Location& loc, std::uint32_t cell_count) {
    if (loc.cell >= cell_count) return "cell " + std::to_string(loc.cell) + " is off the grid";
    if (!(loc.buildings_si >= 0.0) || !std::isfinite(loc.buildings_si)) {
        return "buildings_si must be a non-negative number";
    }
    if (!(loc.contents_si >= 0.0) || !std::isfinite(loc.contents_si)) {
        return "contents_si must be a non-negative number";
    }
    if (loc.buildings_si + loc.contents_si <= 0.0) return "nothing is insured";
    if (!(loc.floor_height_m >= 0.0 && loc.floor_height_m <= 5.0)) {
        return "floor_height_m must be between 0 and 5";
    }
    if (!(loc.deductible >= 0.0)) return "deductible must not be negative";
    if (!(loc.limit > 0.0)) return "limit must be positive";
    return {};
}

namespace {

constexpr std::string_view kHeader =
    "id,cell,construction,occupancy,buildings_si,contents_si,floor_height_m,deductible,limit";

std::vector<std::string_view> split(std::string_view line) {
    std::vector<std::string_view> fields;
    std::size_t start = 0;
    while (true) {
        const std::size_t comma = line.find(',', start);
        fields.push_back(line.substr(start, comma - start));
        if (comma == std::string_view::npos) break;
        start = comma + 1;
    }
    return fields;
}

bool parse_number(std::string_view text, std::uint32_t& out) {
    const char* first = text.data();
    const char* last = text.data() + text.size();
    const auto [ptr, ec] = std::from_chars(first, last, out);
    return ec == std::errc{} && ptr == last;
}

// Floating-point from_chars arrived late in libc++, so doubles go through strtod.
bool parse_number(std::string_view text, double& out) {
    if (text.empty()) return false;
    const std::string copy(text);
    char* end = nullptr;
    out = std::strtod(copy.c_str(), &end);
    return end == copy.c_str() + copy.size() && std::isfinite(out);
}

bool parse_construction(std::string_view text, Construction& out) {
    for (std::size_t i = 0; i < kConstructionCount; ++i) {
        const auto c = static_cast<Construction>(i);
        if (text == to_string(c)) {
            out = c;
            return true;
        }
    }
    return false;
}

}  // namespace

Result<Portfolio> read_portfolio_csv(std::istream& in, std::uint32_t cell_count) {
    Portfolio portfolio;
    std::string line;
    std::size_t line_no = 0;
    auto fail = [&](const std::string& why) {
        return Error{"line " + std::to_string(line_no) + ": " + why};
    };

    if (!std::getline(in, line)) return Error{"portfolio file is empty"};
    ++line_no;
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line != kHeader) return fail("expected header '" + std::string(kHeader) + "'");

    std::vector<bool> seen_ids;
    while (std::getline(in, line)) {
        ++line_no;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line.front() == '#') continue;
        const auto f = split(line);
        if (f.size() != 9) {
            return fail("expected 9 fields, found " + std::to_string(f.size()));
        }
        Location loc;
        if (!parse_number(f[0], loc.id)) return fail("bad id '" + std::string(f[0]) + "'");
        if (!parse_number(f[1], loc.cell)) return fail("bad cell '" + std::string(f[1]) + "'");
        if (!parse_construction(f[2], loc.construction)) {
            return fail("unknown construction '" + std::string(f[2]) + "'");
        }
        if (f[3] == "residential") {
            loc.occupancy = Occupancy::Residential;
        } else if (f[3] == "commercial") {
            loc.occupancy = Occupancy::Commercial;
        } else {
            return fail("unknown occupancy '" + std::string(f[3]) + "'");
        }
        double* numbers[] = {&loc.buildings_si, &loc.contents_si, &loc.floor_height_m,
                             &loc.deductible, &loc.limit};
        for (std::size_t i = 0; i < 5; ++i) {
            if (!parse_number(f[4 + i], *numbers[i])) {
                return fail("bad number '" + std::string(f[4 + i]) + "'");
            }
        }
        if (const std::string why = validate(loc, cell_count); !why.empty()) return fail(why);
        if (loc.id >= seen_ids.size()) seen_ids.resize(static_cast<std::size_t>(loc.id) + 1);
        if (seen_ids[loc.id]) return fail("duplicate id " + std::to_string(loc.id));
        seen_ids[loc.id] = true;
        portfolio.locations.push_back(loc);
    }
    if (portfolio.locations.empty()) return Error{"portfolio has no locations"};
    return portfolio;
}

void write_portfolio_csv(std::ostream& out, std::span<const Location> locations) {
    out << kHeader << '\n';
    for (const auto& l : locations) {
        out << l.id << ',' << l.cell << ',' << to_string(l.construction) << ','
            << to_string(l.occupancy) << ',' << l.buildings_si << ',' << l.contents_si << ','
            << l.floor_height_m << ',' << l.deductible << ',' << l.limit << '\n';
    }
}

CellIndex::CellIndex(std::span<const Location> locations, std::uint32_t cell_count)
    : offsets_(static_cast<std::size_t>(cell_count) + 1, 0), members_(locations.size()) {
    for (const auto& loc : locations) ++offsets_[static_cast<std::size_t>(loc.cell) + 1];
    for (std::size_t i = 1; i < offsets_.size(); ++i) offsets_[i] += offsets_[i - 1];
    std::vector<std::uint32_t> cursor(offsets_.begin(), offsets_.end() - 1);
    for (std::size_t i = 0; i < locations.size(); ++i) {
        members_[cursor[locations[i].cell]++] = static_cast<std::uint32_t>(i);
    }
}

std::span<const std::uint32_t> CellIndex::in_cell(std::uint32_t cell) const noexcept {
    if (static_cast<std::size_t>(cell) + 1 >= offsets_.size()) return {};
    const std::uint32_t begin = offsets_[cell];
    const std::uint32_t end = offsets_[static_cast<std::size_t>(cell) + 1];
    return std::span<const std::uint32_t>(members_).subspan(begin, end - begin);
}

}  // namespace cat
