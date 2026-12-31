#include "vault/codec.hpp"

#include <algorithm>
#include <string>

#include "vault/gf256.hpp"

namespace vault {

std::size_t Stripe::count_present() const {
    return static_cast<std::size_t>(std::count(present.begin(), present.end(), true));
}

std::vector<std::size_t> Stripe::missing() const {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < present.size(); ++i) {
        if (!present[i]) {
            out.push_back(i);
        }
    }
    return out;
}

ReedSolomon::ReedSolomon(std::size_t k, std::size_t m, Matrix generator)
    : k_(k), m_(m), generator_(std::move(generator)) {}

Result<ReedSolomon> ReedSolomon::create(std::size_t k, std::size_t m) {
    if (k == 0 || m == 0) {
        return make_error(ErrorCode::kInvalidArgument,
                          "a stripe needs at least one data and one parity shard");
    }
    auto generator = Matrix::systematic(k, k + m);
    if (!generator) {
        return generator.error();
    }
    return ReedSolomon(k, m, std::move(generator).take());
}

Stripe ReedSolomon::make_stripe(std::size_t shard_size) const {
    Stripe stripe;
    stripe.shards.assign(n(), std::vector<std::uint8_t>(shard_size, 0));
    stripe.present.assign(n(), false);
    return stripe;
}

Status ReedSolomon::check_shape(const Stripe& stripe) const {
    if (stripe.shards.size() != n() || stripe.present.size() != n()) {
        return make_error(ErrorCode::kInvalidArgument,
                          "stripe has " + std::to_string(stripe.shards.size()) +
                              " shards, expected " + std::to_string(n()));
    }
    const std::size_t size = stripe.shard_size();
    for (const auto& shard : stripe.shards) {
        if (shard.size() != size) {
            return make_error(ErrorCode::kInvalidArgument, "shards differ in length");
        }
    }
    return Status{};
}

Result<Stripe> ReedSolomon::split(std::span<const std::uint8_t> data,
                                  std::size_t shard_size) const {
    if (shard_size == 0) {
        return make_error(ErrorCode::kInvalidArgument, "shard size must be positive");
    }
    if (data.size() > k_ * shard_size) {
        return make_error(ErrorCode::kInvalidArgument, "data of " + std::to_string(data.size()) +
                                                           " bytes does not fit one stripe");
    }
    Stripe stripe = make_stripe(shard_size);
    for (std::size_t i = 0; i < k_; ++i) {
        const std::size_t offset = i * shard_size;
        if (offset < data.size()) {
            const std::size_t take = std::min(shard_size, data.size() - offset);
            std::copy_n(data.begin() + static_cast<std::ptrdiff_t>(offset), take,
                        stripe.shards[i].begin());
        }
        stripe.present[i] = true;
    }
    return stripe;
}

Status ReedSolomon::encode(Stripe& stripe) const {
    if (auto shape = check_shape(stripe); !shape) {
        return shape;
    }
    for (std::size_t i = 0; i < k_; ++i) {
        if (!stripe.present[i]) {
            return make_error(ErrorCode::kInvalidArgument, "encode needs every data shard; shard " +
                                                               std::to_string(i) + " is absent");
        }
    }
    const std::size_t size = stripe.shard_size();
    for (std::size_t p = 0; p < m_; ++p) {
        auto& parity = stripe.shards[k_ + p];
        std::fill(parity.begin(), parity.end(), std::uint8_t{0});
        for (std::size_t d = 0; d < k_; ++d) {
            const std::uint8_t coeff = generator_.at(k_ + p, d);
            if (coeff == 0) {
                continue;
            }
            const auto row = gf::mul_row(coeff);
            gf::mul_add(std::span<std::uint8_t>(parity.data(), size),
                        std::span<const std::uint8_t>(stripe.shards[d].data(), size), row);
        }
        stripe.present[k_ + p] = true;
    }
    return Status{};
}

Status ReedSolomon::reconstruct(Stripe& stripe) const {
    if (auto shape = check_shape(stripe); !shape) {
        return shape;
    }
    const std::size_t have = stripe.count_present();
    if (have == n()) {
        return Status{};
    }
    if (have < k_) {
        return make_error(ErrorCode::kTooManyMissing,
                          "only " + std::to_string(have) + " of " + std::to_string(n()) +
                              " shards survive; " + std::to_string(k_) + " are needed");
    }

    // Solve the data shards from any k survivors: take those rows of the generator
    // matrix, invert them, and apply the inverse to the surviving shards.
    std::vector<std::size_t> survivors;
    survivors.reserve(k_);
    for (std::size_t i = 0; i < n() && survivors.size() < k_; ++i) {
        if (stripe.present[i]) {
            survivors.push_back(i);
        }
    }
    auto inverse = generator_.select_rows(survivors).invert();
    if (!inverse) {
        return inverse.error();
    }

    const std::size_t size = stripe.shard_size();
    const auto lost = stripe.missing();
    std::vector<std::vector<std::uint8_t>> rebuilt;
    for (const std::size_t target : lost) {
        if (target >= k_) {
            continue;  // parity is re-encoded once the data is whole
        }
        std::vector<std::uint8_t> out(size, 0);
        for (std::size_t s = 0; s < k_; ++s) {
            const std::uint8_t coeff = inverse.value().at(target, s);
            if (coeff == 0) {
                continue;
            }
            const auto row = gf::mul_row(coeff);
            gf::mul_add(std::span<std::uint8_t>(out.data(), size),
                        std::span<const std::uint8_t>(stripe.shards[survivors[s]].data(), size),
                        row);
        }
        rebuilt.push_back(std::move(out));
    }

    std::size_t next = 0;
    for (const std::size_t target : lost) {
        if (target < k_) {
            stripe.shards[target] = std::move(rebuilt[next++]);
            stripe.present[target] = true;
        }
    }
    if (stripe.count_present() != n()) {
        return encode(stripe);  // fills the missing parity shards
    }
    return Status{};
}

Result<bool> ReedSolomon::verify(const Stripe& stripe) const {
    if (auto shape = check_shape(stripe); !shape) {
        return shape.error();
    }
    if (stripe.count_present() != n()) {
        return make_error(ErrorCode::kInvalidArgument, "verify needs a complete stripe");
    }
    Stripe copy = stripe;
    if (auto status = encode(copy); !status) {
        return status.error();
    }
    for (std::size_t p = k_; p < n(); ++p) {
        if (copy.shards[p] != stripe.shards[p]) {
            return false;
        }
    }
    return true;
}

Result<std::vector<std::uint8_t>> ReedSolomon::join(const Stripe& stripe,
                                                    std::size_t length) const {
    if (auto shape = check_shape(stripe); !shape) {
        return shape.error();
    }
    if (length > k_ * stripe.shard_size()) {
        return make_error(ErrorCode::kInvalidArgument, "requested length exceeds the stripe");
    }
    std::vector<std::uint8_t> out;
    out.reserve(length);
    for (std::size_t i = 0; i < k_ && out.size() < length; ++i) {
        if (!stripe.present[i]) {
            return make_error(ErrorCode::kTooManyMissing,
                              "data shard " + std::to_string(i) + " is absent");
        }
        const std::size_t take = std::min(stripe.shard_size(), length - out.size());
        out.insert(out.end(), stripe.shards[i].begin(),
                   stripe.shards[i].begin() + static_cast<std::ptrdiff_t>(take));
    }
    return out;
}

}  // namespace vault
