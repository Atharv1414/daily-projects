#include "sbr/linalg.hpp"

#include <cmath>
#include <numeric>
#include <utility>

#include "sbr/errors.hpp"

namespace sbr {

LuFactors::LuFactors(Matrix a) : lu_(std::move(a)), pivot_(lu_.rows()) {
    const std::size_t n = lu_.rows();
    if (n != lu_.cols()) throw InputError("LU needs a square matrix");
    std::iota(pivot_.begin(), pivot_.end(), std::size_t{0});
    for (std::size_t k = 0; k < n; ++k) {
        std::size_t best = k;
        for (std::size_t r = k + 1; r < n; ++r) {
            if (std::abs(lu_(r, k)) > std::abs(lu_(best, k))) best = r;
        }
        if (!(std::abs(lu_(best, k)) > 1e-300)) throw CalibrationError("singular matrix");
        if (best != k) {
            for (std::size_t c = 0; c < n; ++c) std::swap(lu_(k, c), lu_(best, c));
            std::swap(pivot_[k], pivot_[best]);
        }
        for (std::size_t r = k + 1; r < n; ++r) {
            const double factor = lu_(r, k) /= lu_(k, k);
            if (factor == 0.0) continue;
            for (std::size_t c = k + 1; c < n; ++c) lu_(r, c) -= factor * lu_(k, c);
        }
    }
}

std::vector<double> LuFactors::solve(std::span<const double> b) const {
    const std::size_t n = pivot_.size();
    if (b.size() != n) throw InputError("right-hand side has the wrong length");
    std::vector<double> x(n);
    for (std::size_t r = 0; r < n; ++r) {
        x[r] = b[pivot_[r]];
        for (std::size_t c = 0; c < r; ++c) x[r] -= lu_(r, c) * x[c];
    }
    for (std::size_t r = n; r-- > 0;) {
        for (std::size_t c = r + 1; c < n; ++c) x[r] -= lu_(r, c) * x[c];
        x[r] /= lu_(r, r);
    }
    return x;
}

std::vector<double> LuFactors::solve_transposed(std::span<const double> b) const {
    // PA = LU, so A'x = b means U'(L'(Px)) = b.
    const std::size_t n = pivot_.size();
    if (b.size() != n) throw InputError("right-hand side has the wrong length");
    std::vector<double> y(b.begin(), b.end());
    for (std::size_t r = 0; r < n; ++r) {
        for (std::size_t c = 0; c < r; ++c) y[r] -= lu_(c, r) * y[c];
        y[r] /= lu_(r, r);
    }
    for (std::size_t r = n; r-- > 0;) {
        for (std::size_t c = r + 1; c < n; ++c) y[r] -= lu_(c, r) * y[c];
    }
    std::vector<double> x(n);
    for (std::size_t r = 0; r < n; ++r) x[pivot_[r]] = y[r];
    return x;
}

}  // namespace sbr
