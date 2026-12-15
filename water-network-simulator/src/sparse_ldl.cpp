#include "hyd/sparse_ldl.hpp"

#include <algorithm>
#include <iterator>
#include <numeric>

namespace hyd {

namespace {
using Index = SparseLdl::Index;
constexpr Index kNoParent = static_cast<Index>(-1);
}  // namespace

std::vector<Index> minimum_degree_order(
    std::size_t size, std::span<const std::pair<std::size_t, std::size_t>> edges) {
    std::vector<std::vector<Index>> neighbours(size);
    for (const auto& [a, b] : edges) {
        if (a == b) continue;
        neighbours[a].push_back(static_cast<Index>(b));
        neighbours[b].push_back(static_cast<Index>(a));
    }
    // buckets[d] holds nodes that had degree d when pushed. Stale entries are skipped on pop,
    // which is cheaper than maintaining linked lists.
    std::vector<std::vector<Index>> buckets(size + 1);
    for (std::size_t v = 0; v < size; ++v) {
        auto& list = neighbours[v];
        std::ranges::sort(list);
        list.erase(std::unique(list.begin(), list.end()), list.end());
    }
    for (std::size_t v = size; v-- > 0;) {
        buckets[neighbours[v].size()].push_back(static_cast<Index>(v));
    }

    std::vector<Index> order;
    order.reserve(size);
    std::vector<char> eliminated(size, 0);
    std::vector<Index> merged;
    std::size_t degree = 0;
    while (order.size() < size) {
        while (buckets[degree].empty()) ++degree;
        const Index v = buckets[degree].back();
        buckets[degree].pop_back();
        if (eliminated[v] || neighbours[v].size() != degree) continue;
        eliminated[v] = 1;
        order.push_back(v);

        // Eliminating v joins all its neighbours to each other.
        const auto clique = std::move(neighbours[v]);
        neighbours[v].clear();
        for (const Index u : clique) {
            merged.clear();
            std::ranges::set_union(neighbours[u], clique, std::back_inserter(merged));
            std::erase_if(merged, [&](Index w) { return w == u || w == v; });
            neighbours[u] = merged;
            buckets[merged.size()].push_back(u);
            degree = std::min(degree, merged.size());
        }
    }
    return order;
}

SparseLdl::SparseLdl(std::size_t size, std::span<const std::pair<std::size_t, std::size_t>> edges,
                     Ordering ordering)
    : n_(size), position_(size), upper_start_(size + 1, 0) {
    for (const auto& [a, b] : edges) {
        if (a >= size || b >= size || a == b) {
            throw std::invalid_argument("off-diagonal entry outside the matrix");
        }
    }
    if (ordering == Ordering::MinimumDegree) {
        order_ = minimum_degree_order(size, edges);
    } else {
        order_.resize(size);
        std::iota(order_.begin(), order_.end(), Index{0});
    }
    for (std::size_t k = 0; k < size; ++k) position_[order_[k]] = static_cast<Index>(k);

    // Sort edges by (column, row) in the permuted matrix and merge repeats into one slot.
    struct Entry {
        Index column, row;
        std::size_t edge;
    };
    std::vector<Entry> entries;
    entries.reserve(edges.size());
    for (std::size_t e = 0; e < edges.size(); ++e) {
        const auto [low, high] = std::minmax(position_[edges[e].first], position_[edges[e].second]);
        entries.push_back({high, low, e});
    }
    std::ranges::sort(entries, {}, [](const Entry& e) { return std::pair{e.column, e.row}; });
    edge_slot_.resize(edges.size());
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const bool repeat = i > 0 && entries[i].column == entries[i - 1].column &&
                            entries[i].row == entries[i - 1].row;
        if (!repeat) {
            upper_row_.push_back(entries[i].row);
            ++upper_start_[entries[i].column + 1];
        }
        edge_slot_[entries[i].edge] = upper_row_.size() - 1;
    }
    std::partial_sum(upper_start_.begin(), upper_start_.end(), upper_start_.begin());
    upper_value_.resize(upper_row_.size());
    analyse();
}

void SparseLdl::analyse() {
    // Row k of L is found by walking the elimination tree up from each entry of column k of the
    // upper triangle. Doing that walk once here gives the tree and the size of every column.
    parent_.assign(n_, kNoParent);
    mark_.assign(n_, 0);
    std::vector<std::size_t> count(n_, 0);
    for (std::size_t k = 0; k < n_; ++k) {
        mark_[k] = static_cast<Index>(k);
        for (auto p = upper_start_[k]; p < upper_start_[k + 1]; ++p) {
            for (Index i = upper_row_[p]; mark_[i] != k; i = parent_[i]) {
                if (parent_[i] == kNoParent) parent_[i] = static_cast<Index>(k);
                ++count[i];
                mark_[i] = static_cast<Index>(k);
            }
        }
    }
    column_start_.assign(n_ + 1, 0);
    std::partial_sum(count.begin(), count.end(), column_start_.begin() + 1);
    factor_row_.resize(column_start_.back());
    factor_value_.resize(column_start_.back());
    pivot_.resize(n_);
    work_.assign(n_, 0.0);
    pattern_.resize(n_);
    column_used_.resize(n_);
    rhs_.resize(n_);
}

void SparseLdl::factor(std::span<const double> diagonal, std::span<const double> off_diagonal) {
    if (diagonal.size() != n_ || off_diagonal.size() != edge_slot_.size()) {
        throw std::invalid_argument("factor(): value arrays do not match the analysed pattern");
    }
    std::ranges::fill(upper_value_, 0.0);
    for (std::size_t e = 0; e < off_diagonal.size(); ++e) {
        upper_value_[edge_slot_[e]] += off_diagonal[e];
    }
    std::ranges::fill(work_, 0.0);
    std::ranges::fill(column_used_, std::size_t{0});

    // Up-looking factorisation: compute row k of L by a sparse triangular solve with the rows
    // already found. `top` grows downwards so pattern_[top..n) ends up in topological order.
    for (std::size_t k = 0; k < n_; ++k) {
        std::size_t top = n_;
        mark_[k] = static_cast<Index>(k);
        for (auto p = upper_start_[k]; p < upper_start_[k + 1]; ++p) {
            Index i = upper_row_[p];
            work_[i] += upper_value_[p];
            std::size_t length = 0;
            for (; mark_[i] != k; i = parent_[i]) {
                pattern_[length++] = i;
                mark_[i] = static_cast<Index>(k);
            }
            while (length > 0) pattern_[--top] = pattern_[--length];
        }
        double pivot = diagonal[order_[k]];
        for (; top < n_; ++top) {
            const Index i = pattern_[top];
            const double value = work_[i];
            work_[i] = 0.0;
            const auto end = column_start_[i] + column_used_[i];
            for (auto p = column_start_[i]; p < end; ++p) {
                work_[factor_row_[p]] -= factor_value_[p] * value;
            }
            const double scaled = value / pivot_[i];
            pivot -= scaled * value;
            factor_row_[end] = static_cast<Index>(k);
            factor_value_[end] = scaled;
            ++column_used_[i];
        }
        if (!(pivot > 0.0)) throw SingularMatrix(order_[k]);  // also catches NaN
        pivot_[k] = pivot;
    }
}

void SparseLdl::solve(std::span<double> b) const {
    for (std::size_t k = 0; k < n_; ++k) rhs_[k] = b[order_[k]];
    for (std::size_t k = 0; k < n_; ++k) {
        const double value = rhs_[k];
        for (auto p = column_start_[k]; p < column_start_[k + 1]; ++p) {
            rhs_[factor_row_[p]] -= factor_value_[p] * value;
        }
    }
    for (std::size_t k = 0; k < n_; ++k) rhs_[k] /= pivot_[k];
    for (std::size_t k = n_; k-- > 0;) {
        double value = rhs_[k];
        for (auto p = column_start_[k]; p < column_start_[k + 1]; ++p) {
            value -= factor_value_[p] * rhs_[factor_row_[p]];
        }
        rhs_[k] = value;
    }
    for (std::size_t k = 0; k < n_; ++k) b[order_[k]] = rhs_[k];
}

}  // namespace hyd
