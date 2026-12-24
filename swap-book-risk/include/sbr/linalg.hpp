#pragma once

#include <cstddef>
#include <span>
#include <vector>

namespace sbr {

/// A small dense row-major matrix.
class Matrix {
  public:
    Matrix() = default;
    Matrix(std::size_t rows, std::size_t cols) : rows_(rows), cols_(cols), data_(rows * cols) {}

    [[nodiscard]] std::size_t rows() const { return rows_; }
    [[nodiscard]] std::size_t cols() const { return cols_; }
    double& operator()(std::size_t r, std::size_t c) { return data_[r * cols_ + c]; }
    double operator()(std::size_t r, std::size_t c) const { return data_[r * cols_ + c]; }

  private:
    std::size_t rows_ = 0;
    std::size_t cols_ = 0;
    std::vector<double> data_;
};

/// LU factorisation with partial pivoting. Factorise once, then solve with A or with its transpose.
class LuFactors {
  public:
    LuFactors() = default;
    explicit LuFactors(Matrix a);

    [[nodiscard]] std::vector<double> solve(std::span<const double> b) const;
    [[nodiscard]] std::vector<double> solve_transposed(std::span<const double> b) const;

  private:
    Matrix lu_;
    std::vector<std::size_t> pivot_;
};

}  // namespace sbr
