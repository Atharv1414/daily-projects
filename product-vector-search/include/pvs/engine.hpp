#pragma once

#include <cstdint>
#include <filesystem>
#include <memory>
#include <mutex>
#include <optional>
#include <shared_mutex>
#include <span>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "pvs/attributes.hpp"
#include "pvs/hnsw.hpp"
#include "pvs/quantizer.hpp"

namespace pvs {

using ProductId = std::uint64_t;

struct Product {
    ProductId id = 0;
    Attributes attributes;
    std::vector<float> embedding;
};

enum class Strategy : std::uint8_t {
    Auto,        ///< let the planner choose
    Exact,       ///< check every row, score every match
    PostFilter,  ///< search first and filter after. Can return short pages; kept for comparison
    Navigate,    ///< graph search through all nodes, keeping matches
    TwoHop,      ///< graph search over matches, bridging the rows between them
};
[[nodiscard]] std::string_view to_string(Strategy strategy) noexcept;

/// What each plan costs, in nanoseconds on the reference laptop. Fitted to `pvs filters`. Only the
/// ratios matter to the choice, so the numbers carry over to other machines reasonably well.
struct PlannerCosts {
    double check_row = 1.5;          ///< exact: test the filter on one row
    double score_match = 45.0;       ///< exact: score one matching row
    double navigate_hit = 1100.0;    ///< navigate: per result kept, before dividing by selectivity
    double two_hop_hit = 2000.0;     ///< two-hop: per result kept
    double two_hop_bridge = 25.0;    ///< two-hop: per result kept and rejected row per match
    double exact_preference = 1.25;  ///< an exact answer is worth paying this much more for
};

struct Plan {
    Strategy strategy = Strategy::Exact;
    double selectivity = 1.0;
    double nanoseconds = 0.0;  ///< predicted
};

/// Picks the cheapest plan that can fill the page, leaning towards the exact scan.
[[nodiscard]] Plan choose_plan(std::size_t rows, double selectivity, std::size_t breadth,
                               const PlannerCosts& costs) noexcept;

struct EngineConfig {
    std::size_t dim = 0;
    HnswParams graph;
    bool quantised = false;  ///< walk the graph on one-byte codes, then re-rank on full vectors
    PlannerCosts costs;
};

struct SearchRequest {
    std::span<const float> embedding;
    std::size_t k = 10;
    std::size_t breadth = 64;  ///< nodes kept while searching: higher is slower and more accurate
    Filter filter;
    Strategy strategy = Strategy::Auto;
};

struct Hit {
    ProductId id = 0;
    float distance = 0.0F;

    friend bool operator==(const Hit&, const Hit&) = default;
};

struct SearchResponse {
    std::vector<Hit> hits;  ///< nearest first
    Plan plan;
    SearchCost cost;
    bool fell_back = false;  ///< the graph ran dry and an exact scan filled the page
};

struct EngineStats {
    std::size_t live = 0;
    std::size_t tombstones = 0;
    std::size_t free_slots = 0;
    std::size_t vector_bytes = 0;
    std::size_t code_bytes = 0;
    std::size_t graph_bytes = 0;
};

/// The parts of an index that a snapshot stores.
struct IndexState {
    explicit IndexState(const EngineConfig& settings)
        : config(settings), vectors(settings.dim), graph(settings.graph) {}

    EngineConfig config;
    VectorSet vectors;
    AttributeTable attributes;
    std::vector<ProductId> ids;
    HnswGraph graph;
    std::optional<CodeSet> codes;
};

/// A product index: many concurrent searches, one writer at a time.
class SearchEngine {
  public:
    explicit SearchEngine(const EngineConfig& config);
    explicit SearchEngine(IndexState state);

    /// Loads into an empty engine, building the graph on `threads` threads. All or nothing.
    void bulk_load(std::span<const Product> products, unsigned threads);
    /// Adds a product or replaces one. An unchanged embedding only updates the attributes.
    void upsert(const Product& product);
    /// Price and stock change all day; this never touches the graph. False if the id is unknown.
    bool update_attributes(ProductId id, const Attributes& attributes);
    /// Hides a product at once. Its node stays as a bridge until `compact`.
    bool remove(ProductId id);
    /// Takes hidden nodes out of the graph, repairs it and frees their slots. Returns how many.
    std::size_t compact();

    [[nodiscard]] SearchResponse search(const SearchRequest& request) const;
    [[nodiscard]] std::optional<Attributes> find(ProductId id) const;
    [[nodiscard]] std::optional<std::vector<float>> embedding(ProductId id) const;
    [[nodiscard]] EngineStats stats() const;

    void save(const std::filesystem::path& path) const;
    [[nodiscard]] static SearchEngine load(const std::filesystem::path& path);

    /// For evaluation code that runs with no writers about.
    [[nodiscard]] const IndexState& state() const noexcept { return state_; }

  private:
    class ScratchLease;

    [[nodiscard]] std::vector<float> checked(std::span<const float> embedding) const;
    [[nodiscard]] std::vector<Neighbour> run(const SearchRequest& request, const float* query,
                                             const CompiledFilter& accept, Strategy strategy,
                                             SearchCost& cost) const;
    [[nodiscard]] std::vector<Neighbour> walk(const float* query, std::size_t breadth,
                                              const CompiledFilter& accept, Traversal traversal,
                                              SearchCost& cost) const;
    void hide(NodeId slot);

    IndexState state_;
    std::unordered_map<ProductId, NodeId> slot_of_;
    std::vector<NodeId> tombstones_;
    std::vector<NodeId> free_;
    // Behind pointers so that the engine can be moved.
    std::unique_ptr<std::shared_mutex> mutex_;
    std::unique_ptr<std::mutex> scratch_mutex_;
    mutable std::vector<std::unique_ptr<SearchScratch>> scratch_pool_;
};

}  // namespace pvs
