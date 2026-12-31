#pragma once

/// Dense matrices over GF(2^8), enough to build and invert erasure-coding matrices.

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

#include "vault/result.hpp"

namespace vault {

class Matrix {
  public:
    Matrix(std::size_t rows, std::size_t cols);

    [[nodiscard]] std::size_t rows() const noexcept { return rows_; }
    [[nodiscard]] std::size_t cols() const noexcept { return cols_; }

    [[nodiscard]] std::uint8_t& at(std::size_t r, std::size_t c);
    [[nodiscard]] std::uint8_t at(std::size_t r, std::size_t c) const;
    [[nodiscard]] std::span<const std::uint8_t> row(std::size_t r) const;

    [[nodiscard]] static Matrix identity(std::size_t n);

    /// Vandermonde matrix v[i][j] = i^j. Every square submatrix of a Vandermonde
    /// matrix over a field is invertible, which is exactly the property erasure
    /// coding needs: any k surviving rows can be solved.
    [[nodiscard]] static Matrix vandermonde(std::size_t rows, std::size_t cols);

    /// A systematic generator matrix: the first k rows are the identity, so the
    /// first k shards are the original data bytes and a read with no failures
    /// needs no arithmetic at all.
    [[nodiscard]] static Result<Matrix> systematic(std::size_t k, std::size_t n);

    [[nodiscard]] Matrix multiply(const Matrix& other) const;

    /// The square matrix made of the given rows, in the order given.
    [[nodiscard]] Matrix select_rows(std::span<const std::size_t> indices) const;

    /// Gauss-Jordan inversion. Fails only if the matrix is singular, which for a
    /// systematic Vandermonde submatrix means a caller passed duplicate rows.
    [[nodiscard]] Result<Matrix> invert() const;

    [[nodiscard]] bool operator==(const Matrix& other) const;

  private:
    std::size_t rows_;
    std::size_t cols_;
    std::vector<std::uint8_t> data_;
};

}  // namespace vault
