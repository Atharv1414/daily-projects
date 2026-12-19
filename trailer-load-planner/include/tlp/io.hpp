// Input and output: manifest CSV, the synthetic manifest generator, the independent plan
// validator, and the text / CSV / SVG reports.
#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "tlp/core.hpp"
#include "tlp/model.hpp"
#include "tlp/packer.hpp"

namespace tlp {

/// One manifest line as the warehouse management system exports it.
struct ManifestLine {
    std::string order_id;
    std::string sku;
    std::string description;
    int qty{1};
    Dims dims;
    double weight_kg{0.0};
    double max_top_load_kg{0.0};
    bool fragile{false};
    bool upright{false};
    int drop{1};
};

inline constexpr std::string_view kManifestHeader =
    "order_id,sku,description,qty,length_mm,width_mm,height_mm,weight_kg,max_top_load_kg,flags,"
    "drop";

/// Parses manifest CSV. Errors name the line and column so a planner can fix the export.
[[nodiscard]] Result<std::vector<ManifestLine>> parse_manifest(std::string_view csv);
[[nodiscard]] std::string write_manifest(const std::vector<ManifestLine>& lines);
/// Expands quantities into individual items with ids "<order>-<sku>-<n>".
[[nodiscard]] std::vector<Item> expand(const std::vector<ManifestLine>& lines);

struct GeneratorOptions {
    std::uint64_t seed{7};
    int drops{4};
    double fill{0.9};  // target share of the trailer floor, before stacking
};

/// A realistic multi-drop delivery from a Midlands regional distribution centre to high-street
/// stores: UK and Euro pallets, half pallets, roll cages and loose fragile cartons.
[[nodiscard]] std::vector<ManifestLine> generate_manifest(const TrailerSpec& trailer,
                                                          const GeneratorOptions& options);

enum class ViolationKind : std::uint8_t {
    kOutOfBounds,
    kOverlap,
    kBadOrientation,
    kUnsupported,
    kOnFragile,
    kStackOverload,
    kBlocksEarlierDrop,
    kStackedOnEarlierDrop,
    kPayload,
    kAxleOverload,
};
[[nodiscard]] std::string_view to_string(ViolationKind kind) noexcept;

struct Violation {
    ViolationKind kind;
    std::string detail;
};

/// Re-checks a plan from scratch, independently of the packer's own bookkeeping.
[[nodiscard]] std::vector<Violation> validate(const std::vector<Item>& items,
                                              const TrailerSpec& trailer, const Plan& plan,
                                              double min_support);

[[nodiscard]] std::string text_report(const std::vector<Item>& items, const TrailerSpec& trailer,
                                      const Plan& plan);
[[nodiscard]] std::string plan_csv(const std::vector<Item>& items, const Plan& plan);
/// Top and side views coloured by drop, plus an axle-load bar chart.
[[nodiscard]] std::string plan_svg(const std::vector<Item>& items, const TrailerSpec& trailer,
                                   const Plan& plan);

}  // namespace tlp
