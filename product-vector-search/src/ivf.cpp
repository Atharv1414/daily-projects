#include "pvs/ivf.hpp"

#include <algorithm>
#include <stdexcept>

#include "pvs/parallel.hpp"
#include "pvs/rng.hpp"

namespace pvs {

void TopK::offer(Neighbour candidate) {
    if (heap_.size() < k_) {
        heap_.push_back(candidate);
        std::push_heap(heap_.begin(), heap_.end());
    } else if (k_ > 0 && candidate < heap_.front()) {
        std::pop_heap(heap_.begin(), heap_.end());
        heap_.back() = candidate;
        std::push_heap(heap_.begin(), heap_.end());
    }
}

std::vector<Neighbour> TopK::take_sorted() {
    std::sort_heap(heap_.begin(), heap_.end());
    return std::move(heap_);
}

namespace {

NodeId nearest_centre(const VectorSet& centres, const float* v) {
    Neighbour best{squared_l2(centres.row(0), v, centres.dim()), 0};
    for (NodeId c = 1; c < centres.size(); ++c) {
        best = std::min(best, Neighbour{squared_l2(centres.row(c), v, centres.dim()), c});
    }
    return best.id;
}

}  // namespace

IvfIndex::IvfIndex(const VectorSet& vectors, IvfParams params, unsigned threads)
    : vectors_(&vectors), centres_(vectors.dim()) {
    if (params.lists == 0 || vectors.size() == 0) {
        throw std::invalid_argument("an IVF index needs vectors and at least one list");
    }
    const std::size_t rows = vectors.size();
    const std::size_t dim = vectors.dim();
    const std::size_t lists = std::min<std::size_t>(params.lists, rows);
    Rng rng(params.seed);
    std::vector<NodeId> order(rows);
    for (std::size_t i = 0; i < rows; ++i) {
        order[i] = static_cast<NodeId>(i);
    }
    const std::size_t training = std::max(lists, std::min(params.training_rows, rows));
    for (std::size_t i = 0; i < training; ++i) {
        std::swap(order[i], order[i + rng.below(static_cast<std::uint32_t>(rows - i))]);
    }
    for (std::size_t c = 0; c < lists; ++c) {
        centres_.push_back(vectors.view(order[c]));
    }

    std::vector<NodeId> home(rows);
    for (std::uint32_t round = 0; round < params.iterations; ++round) {
        parallel_for(0, training, threads, [&](std::size_t i, unsigned) {
            home[i] = nearest_centre(centres_, vectors.row(order[i]));
        });
        std::vector<double> sums(lists * dim, 0.0);
        std::vector<std::size_t> counts(lists, 0);
        for (std::size_t i = 0; i < training; ++i) {
            ++counts[home[i]];
            for (std::size_t d = 0; d < dim; ++d) {
                sums[home[i] * dim + d] += static_cast<double>(vectors.row(order[i])[d]);
            }
        }
        std::vector<float> centre(dim);
        for (NodeId c = 0; c < lists; ++c) {
            if (counts[c] == 0) {
                continue;  // keep the old centre
            }
            for (std::size_t d = 0; d < dim; ++d) {
                centre[d] = static_cast<float>(sums[c * dim + d] / static_cast<double>(counts[c]));
            }
            centres_.assign(c, centre);
        }
    }
    parallel_for(0, rows, threads, [&](std::size_t i, unsigned) {
        home[i] = nearest_centre(centres_, vectors.row(static_cast<NodeId>(i)));
    });
    lists_.resize(lists);
    for (std::size_t i = 0; i < rows; ++i) {
        lists_[home[i]].push_back(static_cast<NodeId>(i));
    }
}

std::vector<Neighbour> IvfIndex::search(const float* query, std::size_t k, std::size_t probes,
                                        const CompiledFilter& accept, SearchCost& cost) const {
    TopK cells(std::min(probes, lists_.size()));
    for (NodeId c = 0; c < centres_.size(); ++c) {
        cells.offer({squared_l2(centres_.row(c), query, centres_.dim()), c});
    }
    cost.distances += centres_.size();
    TopK top(k);
    for (const Neighbour& cell : cells.take_sorted()) {
        for (const NodeId id : lists_[cell.id]) {
            if (accept(id)) {
                ++cost.distances;
                top.offer({squared_l2(vectors_->row(id), query, vectors_->dim()), id});
            }
        }
    }
    return top.take_sorted();
}

}  // namespace pvs
