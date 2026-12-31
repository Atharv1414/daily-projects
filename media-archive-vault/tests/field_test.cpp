/// The field and the matrices it is made of. If these are wrong, nothing above
/// them can be right, so they are checked exhaustively where the field is small
/// enough to allow it (65,536 pairs is nothing).

#include <gtest/gtest.h>

#include <numeric>
#include <vector>

#include "vault/crc32.hpp"
#include "vault/gf256.hpp"
#include "vault/matrix.hpp"

namespace {

TEST(Field, MultiplicationIsCommutative) {
    for (int a = 0; a < 256; ++a) {
        for (int b = 0; b < 256; ++b) {
            EXPECT_EQ(vault::gf::mul(static_cast<std::uint8_t>(a), static_cast<std::uint8_t>(b)),
                      vault::gf::mul(static_cast<std::uint8_t>(b), static_cast<std::uint8_t>(a)));
        }
    }
}

TEST(Field, OneIsTheIdentityAndZeroAbsorbs) {
    for (int a = 0; a < 256; ++a) {
        const auto byte = static_cast<std::uint8_t>(a);
        EXPECT_EQ(vault::gf::mul(byte, 1), byte);
        EXPECT_EQ(vault::gf::mul(byte, 0), 0);
    }
}

TEST(Field, EveryNonZeroElementHasAnInverse) {
    for (int a = 1; a < 256; ++a) {
        const auto byte = static_cast<std::uint8_t>(a);
        EXPECT_EQ(vault::gf::mul(byte, vault::gf::inv(byte)), 1) << "element " << a;
    }
}

TEST(Field, DivisionUndoesMultiplication) {
    for (int a = 0; a < 256; ++a) {
        for (int b = 1; b < 256; ++b) {
            const auto x = static_cast<std::uint8_t>(a);
            const auto y = static_cast<std::uint8_t>(b);
            EXPECT_EQ(vault::gf::div(vault::gf::mul(x, y), y), x);
        }
    }
}

TEST(Field, MultiplicationIsAssociative) {
    for (int a = 0; a < 256; a += 7) {
        for (int b = 0; b < 256; b += 5) {
            for (int c = 0; c < 256; c += 3) {
                const auto x = static_cast<std::uint8_t>(a);
                const auto y = static_cast<std::uint8_t>(b);
                const auto z = static_cast<std::uint8_t>(c);
                EXPECT_EQ(vault::gf::mul(vault::gf::mul(x, y), z),
                          vault::gf::mul(x, vault::gf::mul(y, z)));
            }
        }
    }
}

TEST(Field, MultiplicationDistributesOverXor) {
    for (int a = 0; a < 256; a += 3) {
        for (int b = 0; b < 256; b += 11) {
            for (int c = 0; c < 256; c += 13) {
                const auto x = static_cast<std::uint8_t>(a);
                const auto y = static_cast<std::uint8_t>(b);
                const auto z = static_cast<std::uint8_t>(c);
                EXPECT_EQ(vault::gf::mul(x, static_cast<std::uint8_t>(y ^ z)),
                          static_cast<std::uint8_t>(vault::gf::mul(x, y) ^ vault::gf::mul(x, z)));
            }
        }
    }
}

TEST(Field, PowersMatchRepeatedMultiplication) {
    for (int base = 0; base < 256; base += 17) {
        const auto x = static_cast<std::uint8_t>(base);
        std::uint8_t expected = 1;
        for (std::uint32_t exponent = 0; exponent < 12; ++exponent) {
            EXPECT_EQ(vault::gf::pow(x, exponent), expected) << "base " << base;
            expected = vault::gf::mul(expected, x);
        }
    }
}

TEST(Field, TwoHasFullOrder) {
    // 2 is primitive for this polynomial: its powers run through all 255 non-zero
    // elements before returning to 1, which is what makes the log tables work.
    std::vector<bool> seen(256, false);
    for (std::uint32_t i = 0; i < 255; ++i) {
        const std::uint8_t value = vault::gf::pow(2, i);
        ASSERT_NE(value, 0);
        EXPECT_FALSE(seen[value]) << "power " << i << " repeats";
        seen[value] = true;
    }
    EXPECT_EQ(vault::gf::pow(2, 255), 1);
}

TEST(Field, MulAddScalesAndAccumulates) {
    std::vector<std::uint8_t> dst{1, 2, 3, 4};
    const std::vector<std::uint8_t> src{5, 6, 7, 8};
    const auto row = vault::gf::mul_row(3);
    vault::gf::mul_add(dst, src, row);
    for (std::size_t i = 0; i < dst.size(); ++i) {
        const auto expected =
            static_cast<std::uint8_t>(static_cast<std::uint8_t>(i + 1) ^ vault::gf::mul(3, src[i]));
        EXPECT_EQ(dst[i], expected);
    }
}

TEST(Matrix, IdentityMultipliesToItself) {
    const auto identity = vault::Matrix::identity(5);
    const auto v = vault::Matrix::vandermonde(5, 5);
    EXPECT_TRUE(v.multiply(identity) == v);
    EXPECT_TRUE(identity.multiply(v) == v);
}

TEST(Matrix, InverseTimesMatrixIsIdentity) {
    const auto v = vault::Matrix::vandermonde(6, 6);
    const auto inverse = v.invert();
    ASSERT_TRUE(inverse.ok()) << inverse.error().describe();
    EXPECT_TRUE(v.multiply(inverse.value()) == vault::Matrix::identity(6));
}

TEST(Matrix, SingularMatrixIsRejected) {
    vault::Matrix m(3, 3);
    m.at(0, 0) = 1;
    m.at(1, 1) = 1;  // third row all zero
    const auto inverse = m.invert();
    EXPECT_FALSE(inverse.ok());
    EXPECT_EQ(inverse.error().code, vault::ErrorCode::kSingularMatrix);
}

TEST(Matrix, NonSquareCannotBeInverted) {
    const auto inverse = vault::Matrix::vandermonde(4, 3).invert();
    ASSERT_FALSE(inverse.ok());
    EXPECT_EQ(inverse.error().code, vault::ErrorCode::kInvalidArgument);
}

TEST(Matrix, SystematicGeneratorStartsWithTheIdentity) {
    const auto generator = vault::Matrix::systematic(8, 12);
    ASSERT_TRUE(generator.ok()) << generator.error().describe();
    for (std::size_t r = 0; r < 8; ++r) {
        for (std::size_t c = 0; c < 8; ++c) {
            EXPECT_EQ(generator.value().at(r, c), r == c ? 1 : 0);
        }
    }
}

TEST(Matrix, AnyKRowsOfTheGeneratorAreInvertible) {
    // The property the whole code rests on: every k-subset of the n rows can be
    // solved. Checked exhaustively for 4+3, which is 35 subsets.
    const auto generator = vault::Matrix::systematic(4, 7);
    ASSERT_TRUE(generator.ok());
    int subsets = 0;
    for (std::size_t a = 0; a < 7; ++a) {
        for (std::size_t b = a + 1; b < 7; ++b) {
            for (std::size_t c = b + 1; c < 7; ++c) {
                for (std::size_t d = c + 1; d < 7; ++d) {
                    const std::vector<std::size_t> rows{a, b, c, d};
                    const auto inverse = generator.value().select_rows(rows).invert();
                    EXPECT_TRUE(inverse.ok()) << "rows " << a << b << c << d;
                    ++subsets;
                }
            }
        }
    }
    EXPECT_EQ(subsets, 35);
}

TEST(Matrix, RejectsImpossibleShapes) {
    EXPECT_FALSE(vault::Matrix::systematic(0, 4).ok());
    EXPECT_FALSE(vault::Matrix::systematic(5, 4).ok());
    EXPECT_FALSE(vault::Matrix::systematic(200, 300).ok());
    EXPECT_THROW((vault::Matrix{0, 3}), std::invalid_argument);
}

TEST(Matrix, OutOfRangeAccessThrows) {
    vault::Matrix m(2, 2);
    EXPECT_THROW([&] { return m.at(2, 0); }(), std::out_of_range);
    EXPECT_THROW([&] { return m.row(9); }(), std::out_of_range);
}

TEST(Crc32, MatchesKnownVector) {
    const std::string text = "123456789";
    const auto bytes = std::span<const std::uint8_t>(
        reinterpret_cast<const std::uint8_t*>(text.data()), text.size());
    EXPECT_EQ(vault::crc32(bytes), 0xCBF43926U);
}

TEST(Crc32, DetectsEverySingleBitFlip) {
    std::vector<std::uint8_t> bytes(64);
    std::iota(bytes.begin(), bytes.end(), std::uint8_t{0});
    const std::uint32_t original = vault::crc32(bytes);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        for (int bit = 0; bit < 8; ++bit) {
            bytes[i] = static_cast<std::uint8_t>(bytes[i] ^ (1U << bit));
            EXPECT_NE(vault::crc32(bytes), original);
            bytes[i] = static_cast<std::uint8_t>(bytes[i] ^ (1U << bit));
        }
    }
}

}  // namespace
