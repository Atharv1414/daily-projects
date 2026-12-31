#include "vault/matrix.hpp"

#include <algorithm>
#include <stdexcept>
#include <string>

#include "vault/gf256.hpp"

namespace vault {

Matrix::Matrix(std::size_t rows, std::size_t cols)
    : rows_(rows), cols_(cols), data_(rows * cols, 0) {
    if (rows == 0 || cols == 0) {
        throw std::invalid_argument("matrix dimensions must be positive");
    }
}

std::uint8_t& Matrix::at(std::size_t r, std::size_t c) {
    if (r >= rows_ || c >= cols_) {
        throw std::out_of_range("matrix index out of range");
    }
    return data_[r * cols_ + c];
}

std::uint8_t Matrix::at(std::size_t r, std::size_t c) const {
    if (r >= rows_ || c >= cols_) {
        throw std::out_of_range("matrix index out of range");
    }
    return data_[r * cols_ + c];
}

std::span<const std::uint8_t> Matrix::row(std::size_t r) const {
    if (r >= rows_) {
        throw std::out_of_range("matrix row out of range");
    }
    return std::span<const std::uint8_t>(data_.data() + r * cols_, cols_);
}

Matrix Matrix::identity(std::size_t n) {
    Matrix m(n, n);
    for (std::size_t i = 0; i < n; ++i) {
        m.at(i, i) = 1;
    }
    return m;
}

Matrix Matrix::vandermonde(std::size_t rows, std::size_t cols) {
    Matrix m(rows, cols);
    for (std::size_t r = 0; r < rows; ++r) {
        for (std::size_t c = 0; c < cols; ++c) {
            m.at(r, c) = gf::pow(static_cast<std::uint8_t>(r), static_cast<std::uint32_t>(c));
        }
    }
    return m;
}

Result<Matrix> Matrix::systematic(std::size_t k, std::size_t n) {
    if (k == 0 || n < k) {
        return make_error(ErrorCode::kInvalidArgument, "need 0 < k <= n");
    }
    if (n > 255) {
        return make_error(
            ErrorCode::kInvalidArgument,
            "GF(2^8) supports at most 255 shards per stripe, asked for " + std::to_string(n));
    }
    // Take a tall Vandermonde matrix and change basis by the inverse of its top
    // k x k block. The product keeps the "any k rows are independent" property
    // while making the top block the identity.
    const Matrix full = vandermonde(n, k);
    std::vector<std::size_t> top(k);
    for (std::size_t i = 0; i < k; ++i) {
        top[i] = i;
    }
    auto inverse = full.select_rows(top).invert();
    if (!inverse) {
        return inverse.error();
    }
    return full.multiply(inverse.value());
}

Matrix Matrix::multiply(const Matrix& other) const {
    if (cols_ != other.rows_) {
        throw std::invalid_argument("matrix dimensions do not match for multiply");
    }
    Matrix out(rows_, other.cols_);
    for (std::size_t r = 0; r < rows_; ++r) {
        for (std::size_t c = 0; c < other.cols_; ++c) {
            std::uint8_t acc = 0;
            for (std::size_t i = 0; i < cols_; ++i) {
                acc ^= gf::mul(at(r, i), other.at(i, c));
            }
            out.at(r, c) = acc;
        }
    }
    return out;
}

Matrix Matrix::select_rows(std::span<const std::size_t> indices) const {
    Matrix out(indices.size(), cols_);
    for (std::size_t r = 0; r < indices.size(); ++r) {
        if (indices[r] >= rows_) {
            throw std::out_of_range("selected row out of range");
        }
        for (std::size_t c = 0; c < cols_; ++c) {
            out.at(r, c) = at(indices[r], c);
        }
    }
    return out;
}

Result<Matrix> Matrix::invert() const {
    if (rows_ != cols_) {
        return make_error(ErrorCode::kInvalidArgument, "only square matrices can be inverted");
    }
    Matrix work = *this;
    Matrix out = identity(rows_);

    for (std::size_t col = 0; col < cols_; ++col) {
        std::size_t pivot = col;
        while (pivot < rows_ && work.at(pivot, col) == 0) {
            ++pivot;
        }
        if (pivot == rows_) {
            return make_error(ErrorCode::kSingularMatrix,
                              "no pivot in column " + std::to_string(col));
        }
        if (pivot != col) {
            for (std::size_t c = 0; c < cols_; ++c) {
                std::swap(work.at(col, c), work.at(pivot, c));
                std::swap(out.at(col, c), out.at(pivot, c));
            }
        }
        const std::uint8_t scale = gf::inv(work.at(col, col));
        for (std::size_t c = 0; c < cols_; ++c) {
            work.at(col, c) = gf::mul(work.at(col, c), scale);
            out.at(col, c) = gf::mul(out.at(col, c), scale);
        }
        for (std::size_t r = 0; r < rows_; ++r) {
            if (r == col) {
                continue;
            }
            const std::uint8_t factor = work.at(r, col);
            if (factor == 0) {
                continue;
            }
            for (std::size_t c = 0; c < cols_; ++c) {
                work.at(r, c) ^= gf::mul(factor, work.at(col, c));
                out.at(r, c) ^= gf::mul(factor, out.at(col, c));
            }
        }
    }
    return out;
}

bool Matrix::operator==(const Matrix& other) const {
    return rows_ == other.rows_ && cols_ == other.cols_ && data_ == other.data_;
}

}  // namespace vault
