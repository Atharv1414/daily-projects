#pragma once

#include <cmath>
#include <cstdint>
#include <limits>
#include <numbers>
#include <span>
#include <stdexcept>
#include <vector>

namespace sbr {

class Var;

/// Records arithmetic on `Var` so that one backwards pass gives the derivative of a result with
/// respect to every input. Each thread uses its own tape, made current with Tape::Scope.
class Tape {
  public:
    static constexpr std::uint32_t kConstant = std::numeric_limits<std::uint32_t>::max();

    /// Makes a tape current on this thread, and restores the previous one when it ends.
    class Scope {
      public:
        explicit Scope(Tape& tape) : previous_(active()) { active() = &tape; }
        ~Scope() { active() = previous_; }
        Scope(const Scope&) = delete;
        Scope& operator=(const Scope&) = delete;

      private:
        Tape* previous_;
    };

    [[nodiscard]] static Tape& current() {
        Tape* tape = active();
        if (tape == nullptr) throw std::logic_error("no tape is recording on this thread");
        return *tape;
    }

    /// A new independent variable.
    [[nodiscard]] Var input(double value);

    std::uint32_t record(std::uint32_t a, double da, std::uint32_t b, double db) {
        nodes_.push_back({da, db, a, b});
        return static_cast<std::uint32_t>(nodes_.size() - 1);
    }

    /// Runs the tape backwards from `result`. Afterwards adjoint(x) is d(result)/dx.
    void backward(const Var& result, double seed = 1.0);
    [[nodiscard]] double adjoint(const Var& x) const;
    [[nodiscard]] double adjoint(std::uint32_t node) const { return adjoints_[node]; }

    /// Forgets everything but keeps the memory, so pricing the next trade allocates nothing.
    void rewind() { nodes_.clear(); }
    [[nodiscard]] std::size_t size() const { return nodes_.size(); }

  private:
    struct Node {
        double da;
        double db;
        std::uint32_t a;
        std::uint32_t b;
    };

    static Tape*& active() {
        thread_local Tape* tape = nullptr;
        return tape;
    }

    std::vector<Node> nodes_;
    std::vector<double> adjoints_;
};

/// A double that remembers how it was made. Constants carry no node and cost nothing on the tape.
class Var {
  public:
    Var() = default;
    Var(double value) : value_(value) {}  // NOLINT: implicit so that formulas read naturally

    [[nodiscard]] double value() const { return value_; }
    [[nodiscard]] std::uint32_t node() const { return node_; }
    [[nodiscard]] bool is_constant() const { return node_ == Tape::kConstant; }

    friend Var operator+(const Var& x, const Var& y) {
        return binary(x.value_ + y.value_, x, 1.0, y, 1.0);
    }
    friend Var operator-(const Var& x, const Var& y) {
        return binary(x.value_ - y.value_, x, 1.0, y, -1.0);
    }
    friend Var operator*(const Var& x, const Var& y) {
        return binary(x.value_ * y.value_, x, y.value_, y, x.value_);
    }
    friend Var operator/(const Var& x, const Var& y) {
        const double inverse = 1.0 / y.value_;
        const double quotient = x.value_ * inverse;
        return binary(quotient, x, inverse, y, -quotient * inverse);
    }
    friend Var operator-(const Var& x) { return unary(-x.value_, x, -1.0); }
    Var& operator+=(const Var& y) { return *this = *this + y; }
    Var& operator-=(const Var& y) { return *this = *this - y; }
    Var& operator*=(const Var& y) { return *this = *this * y; }

    /// A function of one variable with known value and slope.
    [[nodiscard]] static Var unary(double value, const Var& x, double slope) {
        if (x.is_constant()) return {value};
        return {value, Tape::current().record(x.node_, slope, Tape::kConstant, 0.0)};
    }

  private:
    friend class Tape;
    Var(double value, std::uint32_t node) : value_(value), node_(node) {}

    static Var binary(double value, const Var& x, double dx, const Var& y, double dy) {
        if (x.is_constant() && y.is_constant()) return {value};
        return {value, Tape::current().record(x.node_, dx, y.node_, dy)};
    }

    double value_ = 0.0;
    std::uint32_t node_ = Tape::kConstant;
};

// The functions pricing code needs, for both double and Var.

inline double exp(double x) { return std::exp(x); }
inline double log(double x) { return std::log(x); }
inline double norm_pdf(double x) {
    return std::exp(-0.5 * x * x) * (std::numbers::inv_sqrtpi / std::numbers::sqrt2);
}
inline double norm_cdf(double x) { return 0.5 * std::erfc(-x / std::numbers::sqrt2); }
inline double value_of(double x) { return x; }

inline Var exp(const Var& x) {
    const double e = std::exp(x.value());
    return Var::unary(e, x, e);
}
inline Var log(const Var& x) { return Var::unary(std::log(x.value()), x, 1.0 / x.value()); }
inline Var norm_pdf(const Var& x) {
    const double p = norm_pdf(x.value());
    return Var::unary(p, x, -x.value() * p);
}
inline Var norm_cdf(const Var& x) {
    return Var::unary(norm_cdf(x.value()), x, norm_pdf(x.value()));
}
inline double value_of(const Var& x) { return x.value(); }

}  // namespace sbr
