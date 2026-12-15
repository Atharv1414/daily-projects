#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace hyd {

enum class Ordering { Natural, MinimumDegree };

/// Thrown when a pivot is not positive: the matrix is not positive definite.
class SingularMatrix : public std::runtime_error {
  public:
    explicit SingularMatrix(std::size_t row)
        : std::runtime_error("matrix is singular at row " + std::to_string(row)), row_(row) {}
    [[nodiscard]] std::size_t row() const { return row_; }

  private:
    std::size_t row_;
};

/// Sparse LDL^T factorisation of a symmetric positive definite matrix whose pattern is a graph.
///
/// The pattern never changes between Newton iterations (or between scenarios on one network), so
/// the ordering and symbolic analysis are done once in the constructor and factor() only redoes
/// the arithmetic. Copying an instance copies that analysis, which is how worker threads get
/// their own workspace without repeating it.
class SparseLdl {
  public:
    using Index = std::uint32_t;

    /// `edges` are the off-diagonal positions (either triangle). Repeats are allowed and their
    /// values are summed, which is what parallel pipes need.
    SparseLdl(std::size_t size, std::span<const std::pair<std::size_t, std::size_t>> edges,
              Ordering ordering = Ordering::MinimumDegree);

    /// `diagonal` has one value per row, `off_diagonal` one per edge passed to the constructor.
    void factor(std::span<const double> diagonal, std::span<const double> off_diagonal);

    /// Solves A x = b in place using the last factorisation.
    void solve(std::span<double> b) const;

    [[nodiscard]] std::size_t size() const { return n_; }
    [[nodiscard]] std::size_t factor_nonzeros() const { return column_start_.back(); }
    [[nodiscard]] std::size_t matrix_nonzeros() const { return upper_row_.size(); }

  private:
    void analyse();

    std::size_t n_;
    std::vector<Index> order_;     // order_[k] = original row eliminated k-th
    std::vector<Index> position_;  // inverse of order_

    // Strict upper triangle of the permuted matrix, by column.
    std::vector<std::size_t> upper_start_;
    std::vector<Index> upper_row_;
    std::vector<std::size_t> edge_slot_;  // where each input edge lands in upper_value_
    std::vector<double> upper_value_;

    std::vector<Index> parent_;  // elimination tree
    std::vector<std::size_t> column_start_;
    std::vector<Index> factor_row_;
    std::vector<double> factor_value_;
    std::vector<double> pivot_;

    // Scratch space for factor() and solve().
    std::vector<double> work_;
    std::vector<Index> pattern_;
    std::vector<Index> mark_;
    std::vector<std::size_t> column_used_;
    mutable std::vector<double> rhs_;
};

/// Elimination order that keeps fill-in low: always remove a node with the fewest neighbours left.
[[nodiscard]] std::vector<SparseLdl::Index> minimum_degree_order(
    std::size_t size, std::span<const std::pair<std::size_t, std::size_t>> edges);

}  // namespace hyd
