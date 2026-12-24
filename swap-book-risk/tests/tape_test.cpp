#include "sbr/tape.hpp"

#include <gtest/gtest.h>

#include <functional>
#include <random>
#include <string>
#include <thread>

namespace sbr {
namespace {

struct Formula {
    std::string name;
    std::function<Var(Var, Var)> f;
};

class TapeFormula : public testing::TestWithParam<Formula> {};

TEST_P(TapeFormula, SlopesMatchFiniteDifferences) {
    const auto& f = GetParam().f;
    const double x = 1.3;
    const double y = 0.7;
    Tape tape;
    const Tape::Scope recording(tape);
    const Var vx = tape.input(x);
    const Var vy = tape.input(y);
    tape.backward(f(vx, vy));
    const double dx = tape.adjoint(vx);
    const double dy = tape.adjoint(vy);
    const double h = 1e-6;
    const auto at = [&f](double a, double b) { return f(Var(a), Var(b)).value(); };
    EXPECT_NEAR(dx, (at(x + h, y) - at(x - h, y)) / (2 * h), 1e-8);
    EXPECT_NEAR(dy, (at(x, y + h) - at(x, y - h)) / (2 * h), 1e-8);
}

INSTANTIATE_TEST_SUITE_P(
    Operations, TapeFormula,
    testing::Values(Formula{"Add", [](Var x, Var y) { return x + y + 2.0; }},
                    Formula{"Subtract", [](Var x, Var y) { return 3.0 - x - y; }},
                    Formula{"Multiply", [](Var x, Var y) { return x * y * x; }},
                    Formula{"Divide", [](Var x, Var y) { return x / y + 1.0 / x; }},
                    Formula{"Negate", [](Var x, Var y) { return -(x * -y); }},
                    Formula{"ExpLog", [](Var x, Var y) { return exp(x * y) * log(x + y); }},
                    Formula{"Normal",
                            [](Var x, Var y) { return norm_cdf(x - y) * norm_pdf(x * y); }},
                    Formula{"Compound",
                            [](Var x, Var y) {
                                Var z = x;
                                z += y;
                                z *= x;
                                z -= y;
                                return z;
                            }}),
    [](const auto& chosen) { return chosen.param.name; });

TEST(Tape, AnInputUsedTwiceAddsUpItsSlopes) {
    Tape tape;
    const Tape::Scope recording(tape);
    const Var x = tape.input(3.0);
    tape.backward(x * x + x);
    EXPECT_DOUBLE_EQ(tape.adjoint(x), 7.0);
}

TEST(Tape, LongRandomChainMatchesFiniteDifferences) {
    const auto chain = [](Var x) {
        std::mt19937 engine(5);
        Var z = x;
        for (int i = 0; i < 400; ++i) {
            const double c = 0.2 + static_cast<double>(engine() % 100) / 100.0;
            switch (engine() % 4) {
                case 0:
                    z = z * c + x;
                    break;
                case 1:
                    z = exp(-z * z) + c;
                    break;
                case 2:
                    z = z / (z * z + c);
                    break;
                default:
                    z = norm_cdf(z) - x * c;
                    break;
            }
        }
        return z;
    };
    Tape tape;
    const Tape::Scope recording(tape);
    const Var x = tape.input(0.4);
    tape.backward(chain(x));
    const double slope = tape.adjoint(x);
    const double h = 1e-6;
    EXPECT_NEAR(slope, (chain(Var(0.4 + h)) - chain(Var(0.4 - h))).value() / (2 * h), 1e-6);
}

TEST(Tape, ConstantsAreFree) {
    Tape tape;
    const Tape::Scope recording(tape);
    const Var x = Var(2.0) * Var(3.0) + exp(Var(0.0));
    EXPECT_DOUBLE_EQ(x.value(), 7.0);
    EXPECT_TRUE(x.is_constant());
    EXPECT_EQ(tape.size(), 0U);
    tape.backward(x);
    EXPECT_EQ(tape.adjoint(x), 0.0);
}

TEST(Tape, RewindStartsAgain) {
    Tape tape;
    const Tape::Scope recording(tape);
    const Var old = tape.input(1.0);
    tape.backward(old * old);
    tape.rewind();
    EXPECT_EQ(tape.size(), 0U);
    const Var x = tape.input(5.0);
    tape.backward(x * x);
    EXPECT_DOUBLE_EQ(tape.adjoint(x), 10.0);
}

TEST(Tape, ScopesNestAndRestore) {
    Tape outer;
    Tape inner;
    const Tape::Scope a(outer);
    {
        const Tape::Scope b(inner);
        EXPECT_EQ(&Tape::current(), &inner);
    }
    EXPECT_EQ(&Tape::current(), &outer);
}

TEST(Tape, EachThreadNeedsItsOwn) {
    Tape tape;
    const Tape::Scope recording(tape);
    bool refused = false;
    std::thread([&refused] {
        try {
            (void)Tape::current();
        } catch (const std::logic_error&) {
            refused = true;
        }
    }).join();
    EXPECT_TRUE(refused);
}

}  // namespace
}  // namespace sbr
