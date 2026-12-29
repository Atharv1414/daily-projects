#pragma once

#include <cstddef>
#include <cstdint>
#include <unordered_map>
#include <vector>

#include "rt/clock.hpp"
#include "rt/model.hpp"
#include "rt/rng.hpp"

namespace rt {

/// A mat read with its time put right by the mat's clock model.
struct CorrectedRead {
    TagId tag = 0;
    MatId mat = 0;
    Millis time_of_day = 0;
    std::int16_t rssi_dbm = 0;
    std::uint8_t antenna = 0;
};

/// Turns a stream of antenna reports into crossings.
///
/// A chip under a gantry answers tens of times across several antennas, and a runner who stops
/// just past the line to find their phone keeps answering. Each cluster of reads for one tag at
/// one mat, within that mat's re-read window, is one crossing. The crossing is stamped with the
/// *earliest* read in the cluster, because the line is crossed once, at the front of the cluster,
/// and the strongest read happens a moment later, directly under the antenna.
///
/// Reads arrive out of order: mats buffer when the mobile signal drops and then send a backlog.
/// So the collector keeps clusters open and only closes them when a read arrives that is clearly
/// later, or when the race is declared over. Closing late costs memory; closing early splits one
/// crossing into two, which is worse, because it looks like a second lap.
class CrossingCollector {
  public:
    explicit CrossingCollector(const Course& course);

    /// Adds one corrected read. Returns the crossings this read closed, if any.
    std::vector<Split> add(const CorrectedRead& read);

    /// Closes every open cluster: call once the mats have finished sending.
    std::vector<Split> flush();

    /// Crossings per tag, in time order, each tagged with the mat.
    [[nodiscard]] const std::unordered_map<TagId, std::vector<Split>>& by_tag() const noexcept {
        return by_tag_;
    }

    [[nodiscard]] std::size_t reads_seen() const noexcept { return reads_seen_; }
    [[nodiscard]] std::size_t crossings() const noexcept { return crossings_; }
    /// Reads that arrived after their cluster had already been closed and published.
    [[nodiscard]] std::size_t late_reads() const noexcept { return late_reads_; }
    /// Reads for a mat the course does not have.
    [[nodiscard]] std::size_t unknown_mat_reads() const noexcept { return unknown_mat_reads_; }

  private:
    struct Cluster {
        Millis first_time = 0;
        Millis last_time = 0;
        std::int16_t best_rssi_dbm = -127;
        std::uint16_t reads = 0;
    };
    struct Key {
        TagId tag;
        MatId mat;
        bool operator==(const Key& other) const noexcept {
            return tag == other.tag && mat == other.mat;
        }
    };
    struct KeyHash {
        std::size_t operator()(const Key& key) const noexcept {
            return static_cast<std::size_t>(mix64((static_cast<std::uint64_t>(key.tag) << 16U) |
                                                  static_cast<std::uint64_t>(key.mat)));
        }
    };

    Split close(const Key& key, const Cluster& cluster);
    void record(const Split& split, TagId tag);

    const Course* course_;
    std::unordered_map<Key, Cluster, KeyHash> open_;
    std::unordered_map<TagId, std::vector<Split>> by_tag_;
    /// Highest closing time already published per tag and mat, so a straggling read is not
    /// mistaken for a fresh crossing.
    std::unordered_map<Key, Millis, KeyHash> closed_until_;
    std::size_t reads_seen_ = 0;
    std::size_t crossings_ = 0;
    std::size_t late_reads_ = 0;
    std::size_t unknown_mat_reads_ = 0;
};

}  // namespace rt
