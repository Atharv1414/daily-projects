#pragma once

#include <cstdint>
#include <span>
#include <vector>

#include "bmm/core.hpp"

namespace bmm {

/// The simple alternative: describe audio by the loudness of 16 frequency bands 7.8 times a
/// second and slide the clip along every second of every recording, keeping the best normalised
/// correlation. No index, so the cost grows with the catalogue.
class BandBaseline {
  public:
    static constexpr std::size_t kBands = 16;
    struct Hit {
        std::uint32_t track = 0;
        double position = 0;  ///< seconds
        double correlation = -1;
    };

    void add(std::span<const float> audio);
    [[nodiscard]] Hit best(std::span<const float> clip) const;
    [[nodiscard]] std::size_t tracks() const { return tracks_.size(); }

  private:
    /// Row-major: one row of kBands log energies per step.
    using Matrix = std::vector<float>;
    [[nodiscard]] static Matrix describe(std::span<const float> audio);
    std::vector<Matrix> tracks_;
};

}  // namespace bmm
