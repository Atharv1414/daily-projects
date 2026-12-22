#include "pvs/engine.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <utility>

#include "pvs/ivf.hpp"
#include "pvs/snapshot.hpp"

namespace pvs {

std::string_view to_string(Strategy strategy) noexcept {
    switch (strategy) {
        case Strategy::Auto:
            return "auto";
        case Strategy::Exact:
            return "exact";
        case Strategy::PostFilter:
            return "post-filter";
        case Strategy::Navigate:
            return "navigate";
        case Strategy::TwoHop:
            return "two-hop";
    }
    return "unknown";
}

Plan choose_plan(std::size_t rows, double selectivity, std::size_t breadth,
                 const PlannerCosts& costs) noexcept {
    const auto n = static_cast<double>(rows);
    const auto b = static_cast<double>(breadth);
    const double matches = n * selectivity;
    const Plan exact{Strategy::Exact, selectivity,
                     n * costs.check_row + matches * costs.score_match};
    if (matches < b) {
        return exact;  // too few matches to fill the search's own working set
    }
    const Plan navigate{Strategy::Navigate, selectivity, b * costs.navigate_hit / selectivity};
    const double rejected_per_match = (1.0 - selectivity) / selectivity;
    const Plan two_hop{Strategy::TwoHop, selectivity,
                       b * (costs.two_hop_hit + costs.two_hop_bridge * rejected_per_match)};
    const Plan graph = navigate.nanoseconds <= two_hop.nanoseconds ? navigate : two_hop;
    return exact.nanoseconds <= costs.exact_preference * graph.nanoseconds ? exact : graph;
}

/// Borrows working memory from the engine's pool for one search.
class SearchEngine::ScratchLease {
  public:
    explicit ScratchLease(const SearchEngine& engine) : engine_(engine) {
        const std::scoped_lock lock(*engine_.scratch_mutex_);
        if (!engine_.scratch_pool_.empty()) {
            scratch_ = std::move(engine_.scratch_pool_.back());
            engine_.scratch_pool_.pop_back();
        } else {
            scratch_ = std::make_unique<SearchScratch>();
        }
    }
    ~ScratchLease() {
        const std::scoped_lock lock(*engine_.scratch_mutex_);
        engine_.scratch_pool_.push_back(std::move(scratch_));
    }
    ScratchLease(const ScratchLease&) = delete;
    ScratchLease& operator=(const ScratchLease&) = delete;

    [[nodiscard]] SearchScratch& operator*() const noexcept { return *scratch_; }

  private:
    const SearchEngine& engine_;
    std::unique_ptr<SearchScratch> scratch_;
};

SearchEngine::SearchEngine(const EngineConfig& config) : SearchEngine(IndexState(config)) {}

SearchEngine::SearchEngine(IndexState state)
    : state_(std::move(state)),
      mutex_(std::make_unique<std::shared_mutex>()),
      scratch_mutex_(std::make_unique<std::mutex>()) {
    for (NodeId slot = 0; slot < state_.ids.size(); ++slot) {
        if (state_.attributes.live(slot)) {
            if (!slot_of_.emplace(state_.ids[slot], slot).second) {
                throw std::invalid_argument("duplicate product id");
            }
        } else {
            (state_.graph.linked(slot) ? tombstones_ : free_).push_back(slot);
        }
    }
}

std::vector<float> SearchEngine::checked(std::span<const float> embedding) const {
    if (embedding.size() != state_.config.dim) {
        throw std::invalid_argument("embedding has the wrong dimension");
    }
    std::vector<float> unit(embedding.begin(), embedding.end());
    if (!normalise(unit)) {
        throw std::invalid_argument("embedding is zero or not finite");
    }
    return unit;
}

void SearchEngine::bulk_load(std::span<const Product> products, unsigned threads) {
    const std::unique_lock lock(*mutex_);
    if (!state_.ids.empty()) {
        throw std::logic_error("bulk_load needs an empty engine");
    }
    // Build off to one side, so that a bad row leaves the engine empty and usable.
    IndexState fresh(state_.config);
    fresh.vectors.reserve(products.size());
    std::unordered_map<ProductId, NodeId> slots;
    slots.reserve(products.size());
    for (const Product& product : products) {
        const auto slot = static_cast<NodeId>(fresh.ids.size());
        if (!slots.emplace(product.id, slot).second) {
            throw std::invalid_argument("duplicate product id");
        }
        fresh.vectors.push_back(checked(product.embedding));
        fresh.attributes.put(slot, product.attributes);
        fresh.ids.push_back(product.id);
    }
    fresh.graph.build(fresh.vectors, threads);
    if (state_.config.quantised) {
        fresh.codes.emplace(state_.config.dim, ScalarQuantizer::fit(fresh.vectors));
        for (NodeId slot = 0; slot < fresh.ids.size(); ++slot) {
            fresh.codes->put(slot, fresh.vectors.view(slot));
        }
    }
    state_ = std::move(fresh);
    slot_of_ = std::move(slots);
}

void SearchEngine::hide(NodeId slot) {
    state_.attributes.kill(slot);
    tombstones_.push_back(slot);
}

void SearchEngine::upsert(const Product& product) {
    const auto unit = checked(product.embedding);
    if (product.attributes.price_pence < 0) {
        throw std::invalid_argument("price cannot be negative");
    }
    const std::unique_lock lock(*mutex_);
    if (const auto found = slot_of_.find(product.id); found != slot_of_.end()) {
        const auto current = state_.vectors.view(found->second);
        if (std::equal(unit.begin(), unit.end(), current.begin())) {
            state_.attributes.put(found->second, product.attributes);
            return;
        }
        hide(found->second);
    }
    NodeId slot = 0;
    if (free_.empty()) {
        slot = static_cast<NodeId>(state_.ids.size());
        state_.vectors.push_back(unit);
        state_.ids.push_back(product.id);
    } else {
        slot = free_.back();
        free_.pop_back();
        state_.vectors.assign(slot, unit);
        state_.ids[slot] = product.id;
    }
    state_.attributes.put(slot, product.attributes);
    if (state_.config.quantised) {
        if (!state_.codes) {
            // Nothing to fit to yet. Three standard deviations of a random unit vector's
            // coordinate covers most embeddings; a bulk load fits the grid properly.
            const float reach = 3.0F / std::sqrt(static_cast<float>(state_.config.dim));
            state_.codes.emplace(state_.config.dim, ScalarQuantizer{-reach, 2.0F * reach / 255.0F});
        }
        state_.codes->put(slot, unit);
    }
    state_.graph.insert(state_.vectors, slot);
    slot_of_[product.id] = slot;
}

bool SearchEngine::update_attributes(ProductId id, const Attributes& attributes) {
    const std::unique_lock lock(*mutex_);
    const auto found = slot_of_.find(id);
    if (found == slot_of_.end()) {
        return false;
    }
    state_.attributes.put(found->second, attributes);
    return true;
}

bool SearchEngine::remove(ProductId id) {
    const std::unique_lock lock(*mutex_);
    const auto found = slot_of_.find(id);
    if (found == slot_of_.end()) {
        return false;
    }
    hide(found->second);
    slot_of_.erase(found);
    return true;
}

std::size_t SearchEngine::compact() {
    const std::unique_lock lock(*mutex_);
    const std::size_t removed = tombstones_.size();
    if (removed > 0) {
        state_.graph.remove_nodes(state_.vectors, tombstones_);
        free_.insert(free_.end(), tombstones_.begin(), tombstones_.end());
        tombstones_.clear();
    } else {
        state_.graph.relink_unreachable(state_.vectors);  // single inserts can strand old nodes
    }
    return removed;
}

std::vector<Neighbour> SearchEngine::walk(const float* query, std::size_t breadth,
                                          const CompiledFilter& accept, Traversal traversal,
                                          SearchCost& cost) const {
    const ScratchLease scratch(*this);
    const std::size_t dim = state_.config.dim;
    const auto full = [&](NodeId slot) { return squared_l2(query, state_.vectors.row(slot), dim); };
    if (!state_.codes) {
        return state_.graph.search(full, accept, breadth, traversal, *scratch, cost);
    }
    std::vector<std::uint8_t> code(dim);
    state_.codes->quantizer().encode({query, dim}, code);
    const auto rough = [&](NodeId slot) {
        return static_cast<float>(squared_l2_codes(code.data(), state_.codes->row(slot), dim));
    };
    auto found = state_.graph.search(rough, accept, breadth, traversal, *scratch, cost);
    for (Neighbour& neighbour : found) {
        neighbour.distance = full(neighbour.id);
    }
    cost.distances += found.size();
    std::sort(found.begin(), found.end());
    return found;
}

std::vector<Neighbour> SearchEngine::run(const SearchRequest& request, const float* query,
                                         const CompiledFilter& accept, Strategy strategy,
                                         SearchCost& cost) const {
    const std::size_t breadth = std::max(request.breadth, request.k);
    if (strategy == Strategy::Navigate || strategy == Strategy::TwoHop) {
        return walk(query, breadth, accept,
                    strategy == Strategy::TwoHop ? Traversal::TwoHop : Traversal::Navigate, cost);
    }
    if (strategy == Strategy::PostFilter) {
        const CompiledFilter anything(state_.attributes, Filter{});
        auto found = walk(query, breadth, anything, Traversal::Navigate, cost);
        std::erase_if(found, [&accept](const Neighbour& n) { return !accept(n.id); });
        return found;
    }
    TopK top(request.k);
    for (const NodeId slot : accept.matches()) {
        ++cost.distances;
        top.offer({squared_l2(query, state_.vectors.row(slot), state_.config.dim), slot});
    }
    return top.take_sorted();
}

SearchResponse SearchEngine::search(const SearchRequest& request) const {
    if (request.k == 0) {
        throw std::invalid_argument("k must be positive");
    }
    const auto query = checked(request.embedding);
    const std::shared_lock lock(*mutex_);
    const CompiledFilter accept(state_.attributes, request.filter);

    SearchResponse response;
    if (request.strategy == Strategy::Auto) {
        const double selectivity = request.filter.empty() && tombstones_.empty() && free_.empty()
                                       ? 1.0
                                       : accept.estimate_selectivity();
        response.plan = choose_plan(state_.ids.size(), selectivity,
                                    std::max(request.breadth, request.k), state_.config.costs);
    } else {
        response.plan.strategy = request.strategy;
    }
    auto found = run(request, query.data(), accept, response.plan.strategy, response.cost);
    if (found.size() < request.k && request.strategy == Strategy::Auto &&
        response.plan.strategy != Strategy::Exact) {
        // The matching nodes may sit in an island that the walk never reached. An exact scan
        // settles it: the page is short only if the shop really has nothing more to show.
        found = run(request, query.data(), accept, Strategy::Exact, response.cost);
        response.fell_back = true;
    }
    found.resize(std::min(found.size(), request.k));
    response.hits.reserve(found.size());
    for (const Neighbour& neighbour : found) {
        response.hits.push_back({state_.ids[neighbour.id], neighbour.distance});
    }
    return response;
}

std::optional<Attributes> SearchEngine::find(ProductId id) const {
    const std::shared_lock lock(*mutex_);
    const auto found = slot_of_.find(id);
    return found == slot_of_.end() ? std::nullopt
                                   : std::optional(state_.attributes.get(found->second));
}

std::optional<std::vector<float>> SearchEngine::embedding(ProductId id) const {
    const std::shared_lock lock(*mutex_);
    const auto found = slot_of_.find(id);
    if (found == slot_of_.end()) {
        return std::nullopt;
    }
    const auto view = state_.vectors.view(found->second);
    return std::vector<float>(view.begin(), view.end());
}

EngineStats SearchEngine::stats() const {
    const std::shared_lock lock(*mutex_);
    return {slot_of_.size(),
            tombstones_.size(),
            free_.size(),
            state_.vectors.raw().size() * sizeof(float),
            state_.codes ? state_.codes->bytes() : 0,
            state_.graph.memory_bytes()};
}

void SearchEngine::save(const std::filesystem::path& path) const {
    const std::shared_lock lock(*mutex_);
    write_snapshot(state_, path);
}

SearchEngine SearchEngine::load(const std::filesystem::path& path) {
    return SearchEngine(read_snapshot(path));
}

}  // namespace pvs
