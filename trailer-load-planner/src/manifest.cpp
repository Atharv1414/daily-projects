#include <charconv>
#include <cstdlib>
#include <sstream>

#include "tlp/io.hpp"

namespace tlp {

namespace {

std::vector<std::string_view> split(std::string_view line, char sep) {
    std::vector<std::string_view> out;
    std::size_t start = 0;
    for (;;) {
        const std::size_t pos = line.find(sep, start);
        if (pos == std::string_view::npos) {
            out.push_back(line.substr(start));
            return out;
        }
        out.push_back(line.substr(start, pos - start));
        start = pos + 1;
    }
}

std::string_view trim(std::string_view s) {
    while (!s.empty() && (s.front() == ' ' || s.front() == '\t')) {
        s.remove_prefix(1);
    }
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t' || s.back() == '\r')) {
        s.remove_suffix(1);
    }
    return s;
}

Error at(std::size_t line, std::string_view column, std::string_view problem) {
    std::ostringstream os;
    os << "line " << line << ", " << column << ": " << problem;
    return Error{os.str()};
}

std::optional<std::int64_t> to_int(std::string_view s) {
    std::int64_t v = 0;
    const auto* end = s.data() + s.size();
    const auto [ptr, ec] = std::from_chars(s.data(), end, v);
    if (ec != std::errc{} || ptr != end) {
        return std::nullopt;
    }
    return v;
}

std::optional<double> to_double(std::string_view s) {
    if (s.empty()) {
        return std::nullopt;
    }
    const std::string copy(s);  // strtod needs a terminated string
    char* end = nullptr;
    const double v = std::strtod(copy.c_str(), &end);
    if (end != copy.c_str() + copy.size()) {
        return std::nullopt;
    }
    return v;
}

}  // namespace

Result<std::vector<ManifestLine>> parse_manifest(std::string_view csv) {
    std::vector<ManifestLine> lines;
    std::size_t number = 0;
    bool header_seen = false;
    for (std::string_view raw : split(csv, '\n')) {
        ++number;
        const std::string_view line = trim(raw);
        if (line.empty() || line.front() == '#') {
            continue;
        }
        if (!header_seen) {
            if (line != kManifestHeader) {
                return at(number, "header", "expected '" + std::string(kManifestHeader) + "'");
            }
            header_seen = true;
            continue;
        }
        if (line.find('"') != std::string_view::npos) {
            return at(number, "row", "quoted fields are not supported; remove commas from text");
        }
        const auto f = split(line, ',');
        if (f.size() != 11) {
            return at(number, "row", "expected 11 fields, found " + std::to_string(f.size()));
        }
        ManifestLine m;
        m.order_id = std::string(trim(f[0]));
        m.sku = std::string(trim(f[1]));
        m.description = std::string(trim(f[2]));
        if (m.order_id.empty() || m.sku.empty()) {
            return at(number, "order_id/sku", "must not be empty");
        }
        const auto qty = to_int(trim(f[3]));
        if (!qty || *qty < 1 || *qty > 500) {
            return at(number, "qty", "must be a whole number from 1 to 500");
        }
        m.qty = static_cast<int>(*qty);
        const std::array<std::string_view, 3> dim_names{"length_mm", "width_mm", "height_mm"};
        std::array<Mm, 3> dims{};
        for (std::size_t i = 0; i < 3; ++i) {
            const auto v = to_int(trim(f[4 + i]));
            if (!v || *v <= 0 || *v > 20000) {
                return at(number, dim_names[i], "must be a whole number of millimetres, 1-20000");
            }
            dims[i] = *v;
        }
        m.dims = {dims[0], dims[1], dims[2]};
        const auto weight = to_double(trim(f[7]));
        if (!weight || *weight <= 0.0 || *weight > 30000.0) {
            return at(number, "weight_kg", "must be a positive number of kilograms");
        }
        m.weight_kg = *weight;
        const auto top = to_double(trim(f[8]));
        if (!top || *top < 0.0) {
            return at(number, "max_top_load_kg", "must be zero or more");
        }
        m.max_top_load_kg = *top;
        for (std::string_view flag : split(trim(f[9]), ';')) {
            flag = trim(flag);
            if (flag.empty()) {
                continue;
            }
            if (flag == "fragile") {
                m.fragile = true;
            } else if (flag == "upright") {
                m.upright = true;
            } else {
                return at(number, "flags",
                          "unknown flag '" + std::string(flag) + "' (use fragile, upright)");
            }
        }
        const auto drop = to_int(trim(f[10]));
        if (!drop || *drop < 1 || *drop > 99) {
            return at(number, "drop", "must be a delivery stop number from 1 to 99");
        }
        m.drop = static_cast<int>(*drop);
        lines.push_back(std::move(m));
    }
    if (!header_seen) {
        return Error{"manifest is empty"};
    }
    return lines;
}

std::string write_manifest(const std::vector<ManifestLine>& lines) {
    std::ostringstream os;
    os << kManifestHeader << '\n';
    for (const ManifestLine& m : lines) {
        std::string flags;
        if (m.fragile) {
            flags = "fragile";
        }
        if (m.upright) {
            flags += flags.empty() ? "upright" : ";upright";
        }
        os << m.order_id << ',' << m.sku << ',' << m.description << ',' << m.qty << ','
           << m.dims.length << ',' << m.dims.width << ',' << m.dims.height << ',' << m.weight_kg
           << ',' << m.max_top_load_kg << ',' << flags << ',' << m.drop << '\n';
    }
    return os.str();
}

std::vector<Item> expand(const std::vector<ManifestLine>& lines) {
    std::vector<Item> items;
    for (const ManifestLine& m : lines) {
        for (int n = 1; n <= m.qty; ++n) {
            Item it;
            it.id = m.order_id + "-" + m.sku + "-" + std::to_string(n);
            it.sku = m.sku;
            it.description = m.description;
            it.dims = m.dims;
            it.weight_kg = m.weight_kg;
            it.max_top_load_kg = m.max_top_load_kg;
            it.fragile = m.fragile;
            it.upright = m.upright;
            it.drop = m.drop;
            items.push_back(std::move(it));
        }
    }
    return items;
}

}  // namespace tlp
