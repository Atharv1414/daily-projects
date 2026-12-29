#pragma once

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <deque>
#include <memory>
#include <mutex>
#include <span>
#include <thread>
#include <unordered_map>
#include <vector>

#include "rt/clock.hpp"
#include "rt/crossings.hpp"
#include "rt/model.hpp"

namespace rt {

struct PipelineStats {
    std::size_t reads_accepted = 0;
    std::size_t reads_unknown_tag = 0;
    std::size_t reads_unknown_mat = 0;
    std::size_t crossings = 0;
    std::size_t late_reads = 0;
    /// Times a producer had to wait because a worker's queue was full.
    std::size_t back_pressure_waits = 0;
    std::size_t deepest_queue = 0;
};

/// Takes reads off the mats, corrects their clocks and builds crossings, on several threads.
///
/// Work is split by tag, not by mat: every read for one chip then lands on the same worker, so a
/// crossing is built without any shared state and no lock is held while the clusters are
/// updated. Splitting by mat would be the obvious choice — one mat, one feed — but then the
/// finish mat, which produces as many reads as everything else together, would be one thread's
/// work while the rest idled.
///
/// Each worker has a bounded queue. When a queue fills, the feeding thread waits rather than
/// buffering without limit: a timing truck has a few gigabytes, and a run of reads that cannot
/// be kept up with must slow the reader down, not be dropped or swallow the memory.
class IngestPipeline {
  public:
    IngestPipeline(const Course& course, std::unordered_map<MatId, ClockModel> clocks,
                   const std::vector<Entrant>& entrants, std::size_t workers = 4,
                   std::size_t queue_capacity = 4096);
    ~IngestPipeline();

    IngestPipeline(const IngestPipeline&) = delete;
    IngestPipeline& operator=(const IngestPipeline&) = delete;
    IngestPipeline(IngestPipeline&&) = delete;
    IngestPipeline& operator=(IngestPipeline&&) = delete;

    /// Feeds a batch of raw reads. Blocks while any worker's queue is full.
    void submit(std::span<const TagRead> reads);

    /// Closes the feed, waits for the workers and merges their crossings.
    std::unordered_map<TagId, std::vector<Split>> finish();

    [[nodiscard]] PipelineStats stats() const;
    /// Mats whose clock could not be fitted by a line, for the result builder to hold.
    [[nodiscard]] std::vector<MatId> untrusted_mats() const;

  private:
    struct Shard;

    void run(Shard& shard);
    void hand_over(Shard& shard, std::vector<TagRead>& batch);

    const Course* course_;
    std::unordered_map<MatId, ClockModel> clocks_;
    std::unordered_map<TagId, bool> known_tags_;
    std::vector<std::unique_ptr<Shard>> shards_;
    std::vector<std::jthread> threads_;
    /// How many reads are handed to a worker at a time, never more than a queue holds.
    std::size_t chunk_ = 1;
    std::atomic<std::size_t> back_pressure_waits_{0};
    bool finished_ = false;
};

}  // namespace rt
