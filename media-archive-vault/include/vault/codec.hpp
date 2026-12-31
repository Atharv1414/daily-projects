#pragma once

/// Reed-Solomon erasure coding over GF(2^8), in systematic form.
///
/// A stripe is k data shards plus m parity shards. Any k of the n = k + m shards are
/// enough to rebuild the whole stripe, so the archive survives any m simultaneous
/// losses while storing only n/k times the bytes (1.5x for 8+4, against 3x for
/// three-way replication).

#include <cstddef>
#include <cstdint>
#include <vector>

#include "vault/matrix.hpp"
#include "vault/result.hpp"

namespace vault {

/// One stripe's shards. `present[i]` is false for a shard that is missing or has
/// failed its checksum; its bytes are then meaningless until reconstruction.
struct Stripe {
    std::vector<std::vector<std::uint8_t>> shards;
    std::vector<bool> present;

    [[nodiscard]] std::size_t count_present() const;
    [[nodiscard]] std::vector<std::size_t> missing() const;
    [[nodiscard]] std::size_t shard_size() const { return shards.empty() ? 0 : shards[0].size(); }
};

class ReedSolomon {
  public:
    /// k data shards, m parity shards. Fails if k + m exceeds the 255 elements of
    /// the field, or if either is zero.
    [[nodiscard]] static Result<ReedSolomon> create(std::size_t k, std::size_t m);

    [[nodiscard]] std::size_t k() const noexcept { return k_; }
    [[nodiscard]] std::size_t m() const noexcept { return m_; }
    [[nodiscard]] std::size_t n() const noexcept { return k_ + m_; }
    [[nodiscard]] const Matrix& generator() const noexcept { return generator_; }

    /// Builds an empty stripe of n shards of `shard_size` bytes, all absent.
    [[nodiscard]] Stripe make_stripe(std::size_t shard_size) const;

    /// Splits `data` into the k data shards of one stripe, zero-padding the tail.
    /// The logical length is recorded by the caller, not inside the stripe.
    [[nodiscard]] Result<Stripe> split(std::span<const std::uint8_t> data,
                                       std::size_t shard_size) const;

    /// Computes the m parity shards from the k data shards.
    [[nodiscard]] Status encode(Stripe& stripe) const;

    /// Rebuilds every absent shard, given at least k present ones. The data shards
    /// are solved first, then any missing parity is re-encoded from them.
    [[nodiscard]] Status reconstruct(Stripe& stripe) const;

    /// True when the parity shards match the data shards. Used by the scrubber to
    /// catch corruption that slipped past the per-shard checksum.
    [[nodiscard]] Result<bool> verify(const Stripe& stripe) const;

    /// The data bytes of a complete stripe, concatenated, trimmed to `length`.
    [[nodiscard]] Result<std::vector<std::uint8_t>> join(const Stripe& stripe,
                                                         std::size_t length) const;

  private:
    ReedSolomon(std::size_t k, std::size_t m, Matrix generator);

    [[nodiscard]] Status check_shape(const Stripe& stripe) const;

    std::size_t k_;
    std::size_t m_;
    Matrix generator_;  // n x k, top k rows the identity
};

}  // namespace vault
