#pragma once

#include <cstdint>
#include <vector>

#include "pvs/attributes.hpp"
#include "pvs/distance.hpp"
#include "pvs/hnsw.hpp"

namespace pvs {

struct IvfParams {
    std::uint32_t lists = 256;
    std::uint32_t iterations = 8;
    std::size_t training_rows = 20'000;
    std::uint64_t seed = 11;
};

/// Inverted-file index: k-means cells, and a query scans the nearest few. The simple baseline the
/// graph has to beat.
class IvfIndex {
  public:
    IvfIndex(const VectorSet& vectors, IvfParams params, unsigned threads);

    [[nodiscard]] std::vector<Neighbour> search(const float* query, std::size_t k,
                                                std::size_t probes, const CompiledFilter& accept,
                                                SearchCost& cost) const;
    [[nodiscard]] std::size_t list_count() const noexcept { return lists_.size(); }

  private:
    const VectorSet* vectors_;
    VectorSet centres_;
    std::vector<std::vector<NodeId>> lists_;
};

/// Keeps the `k` nearest of everything offered to it.
class TopK {
  public:
    explicit TopK(std::size_t k) : k_(k) {}
    void offer(Neighbour candidate);
    [[nodiscard]] std::vector<Neighbour> take_sorted();

  private:
    std::size_t k_;
    std::vector<Neighbour> heap_;
};

}  // namespace pvs
