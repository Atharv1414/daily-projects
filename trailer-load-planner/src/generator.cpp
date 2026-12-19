#include <array>
#include <cmath>

#include "tlp/io.hpp"

namespace tlp {

namespace {

struct Template {
    const char* sku;
    const char* description;
    Mm length;
    Mm width;
    Mm min_height;
    Mm max_height;
    int min_kg;
    int max_kg;
    double top_load_kg;  // for low units; tall units get 60% of it
    bool fragile;
    bool upright;
    int max_qty;
    int weight;  // relative frequency
};

// Pennyfold Stores (fictional): a Midlands high-street grocer served from a Daventry RDC.
constexpr std::array kCatalogue{
    Template{"UKP-AMB", "Ambient grocery UK pallet", 1200, 1000, 1150, 1700, 380, 760, 1000.0,
             false, true, 4, 30},
    Template{"UKP-DRK", "Soft drinks UK pallet", 1200, 1000, 1100, 1300, 850, 1050, 1000.0, false,
             true, 3, 14},
    Template{"EUR-HBC", "Health and beauty Euro pallet", 1200, 800, 1000, 1500, 180, 320, 400.0,
             false, true, 3, 14},
    Template{"HLF-CHL", "Household half pallet", 800, 600, 700, 1000, 120, 260, 250.0, false, true,
             4, 10},
    Template{"CGE-GMR", "General merchandise roll cage", 800, 720, 1700, 1750, 120, 280, 0.0, false,
             true, 6, 16},
    Template{"CTN-SNK", "Crisps and snacks carton", 600, 400, 380, 380, 3, 5, 0.0, true, false, 12,
             10},
    Template{"CTN-PET", "Pet food carton", 500, 350, 250, 250, 15, 22, 60.0, false, false, 10, 6},
};

const Template& pick(SplitMix64& rng) {
    int total = 0;
    for (const Template& t : kCatalogue) {
        total += t.weight;
    }
    auto roll = static_cast<int>(rng.below(static_cast<std::uint64_t>(total)));
    for (const Template& t : kCatalogue) {
        if (roll < t.weight) {
            return t;
        }
        roll -= t.weight;
    }
    return kCatalogue.front();
}

}  // namespace

std::vector<ManifestLine> generate_manifest(const TrailerSpec& trailer,
                                            const GeneratorOptions& options) {
    SplitMix64 rng(options.seed);
    const int drops = std::max(1, options.drops);
    const double target = options.fill * static_cast<double>(trailer.internal.base_area());
    const double weight_cap = 0.95 * trailer.max_payload_kg;
    std::vector<ManifestLine> lines;
    std::vector<int> order_counter(static_cast<std::size_t>(drops), 0);
    double footprint = 0.0;
    double weight = 0.0;
    for (int guard = 0; guard < 400 && footprint < target; ++guard) {
        const int drop = 1 + guard % drops;
        const Template& t = pick(rng);
        ManifestLine m;
        auto& counter = order_counter[static_cast<std::size_t>(drop - 1)];
        ++counter;
        m.order_id = "PF" + std::to_string(drop) + std::to_string(100 + counter);
        m.sku = t.sku;
        m.description = t.description;
        m.qty = static_cast<int>(rng.between(1, t.max_qty));
        m.dims = {t.length, t.width, rng.between(t.min_height, t.max_height)};
        // Round to the nearest 10 mm and 5 kg, as warehouse systems do.
        m.dims.height = (m.dims.height / 10) * 10;
        const auto kg = rng.between(t.min_kg, t.max_kg);
        m.weight_kg = t.max_kg > 50 ? static_cast<double>((kg / 5) * 5) : static_cast<double>(kg);
        m.max_top_load_kg = m.dims.height > 1350 ? std::round(t.top_load_kg * 0.6) : t.top_load_kg;
        m.fragile = t.fragile;
        m.upright = t.upright;
        m.drop = drop;
        const double line_weight = m.weight_kg * m.qty;
        if (weight + line_weight > weight_cap) {
            continue;
        }
        // Stackable units take roughly half a floor slot each; cartons ride on top.
        double factor = m.max_top_load_kg > 0.0 && m.dims.height <= 1350 ? 0.55 : 1.0;
        if (!m.upright) {
            factor = 0.1;
        }
        footprint += factor * static_cast<double>(m.dims.base_area()) * m.qty;
        weight += line_weight;
        lines.push_back(std::move(m));
    }
    return lines;
}

}  // namespace tlp
