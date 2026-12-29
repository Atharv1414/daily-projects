#include "rt/pipeline.hpp"

#include <algorithm>
#include <cstddef>
#include <utility>
#include <vector>

#include "rt/rng.hpp"

namespace rt {

namespace {
/// How many reads are handed to a worker at a time.
constexpr std::size_t kChunkSize = 512;
}  // namespace

struct IngestPipeline::Shard {
    Shard(const Course& course, std::size_t queue_capacity)
        : collector(course), capacity(queue_capacity) {}

    CrossingCollector collector;
    std::size_t capacity;
    std::mutex mutex;
    std::condition_variable has_room;
    std::condition_variable has_work;
    std::deque<TagRead> queue;
    bool closed = false;
    std::size_t deepest = 0;
    std::size_t unknown_tag = 0;
    std::size_t accepted = 0;
};

IngestPipeline::IngestPipeline(const Course& course, std::unordered_map<MatId, ClockModel> clocks,
                               const std::vector<Entrant>& entrants, std::size_t workers,
                               std::size_t queue_capacity)
    : course_(&course), clocks_(std::move(clocks)) {
    known_tags_.reserve(entrants.size() * 2);
    for (const Entrant& entrant : entrants) {
        known_tags_[entrant.tag] = true;
    }
    chunk_ = std::clamp<std::size_t>(queue_capacity, 1, kChunkSize);
    const std::size_t count = std::max<std::size_t>(workers, 1);
    shards_.reserve(count);
    for (std::size_t index = 0; index < count; ++index) {
        shards_.push_back(
            std::make_unique<Shard>(course, std::max<std::size_t>(queue_capacity, 1)));
    }
    threads_.reserve(count);
    for (std::size_t index = 0; index < count; ++index) {
        threads_.emplace_back([this, index] { run(*shards_[index]); });
    }
}

IngestPipeline::~IngestPipeline() {
    if (!finished_) {
        for (auto& shard : shards_) {
            const std::lock_guard<std::mutex> lock(shard->mutex);
            shard->closed = true;
            shard->has_work.notify_all();
        }
    }
}

void IngestPipeline::submit(std::span<const TagRead> reads) {
    // Reads are handed over in chunks, not one at a time. Locking per read made the queue itself
    // the bottleneck: with work this small per read, the lock and the wake-up cost more than the
    // clock correction and the clustering together, and adding workers made it slower.
    std::vector<std::vector<TagRead>> buckets(shards_.size());
    for (std::vector<TagRead>& bucket : buckets) {
        bucket.reserve(chunk_);
    }

    for (const TagRead& read : reads) {
        // Hashing the tag spreads the work evenly even though bibs are issued in blocks: taking
        // the low bits alone would send whole clubs, who often finish together, to one worker.
        const std::size_t index = static_cast<std::size_t>(mix64(read.tag) % shards_.size());
        buckets[index].push_back(read);
        if (buckets[index].size() >= chunk_) {
            hand_over(*shards_[index], buckets[index]);
        }
    }
    for (std::size_t index = 0; index < buckets.size(); ++index) {
        if (!buckets[index].empty()) {
            hand_over(*shards_[index], buckets[index]);
        }
    }
}

void IngestPipeline::hand_over(Shard& shard, std::vector<TagRead>& batch) {
    {
        std::unique_lock<std::mutex> lock(shard.mutex);
        if (shard.queue.size() + batch.size() > shard.capacity) {
            // A full queue slows the feed down rather than growing without limit: a timing truck
            // has a few gigabytes, and a backlog that cannot be kept up with has to push back.
            back_pressure_waits_.fetch_add(1, std::memory_order_relaxed);
            shard.has_room.wait(lock, [&shard, &batch] {
                return shard.queue.size() + batch.size() <= shard.capacity || shard.queue.empty();
            });
        }
        shard.queue.insert(shard.queue.end(), batch.begin(), batch.end());
        shard.deepest = std::max(shard.deepest, shard.queue.size());
    }
    shard.has_work.notify_one();
    batch.clear();
}

void IngestPipeline::run(Shard& shard) {
    std::vector<TagRead> batch;
    for (;;) {
        {
            std::unique_lock<std::mutex> lock(shard.mutex);
            shard.has_work.wait(lock, [&shard] { return !shard.queue.empty() || shard.closed; });
            if (shard.queue.empty() && shard.closed) {
                return;
            }
            // Taking the whole queue at once keeps the lock held for as little time as possible:
            // correcting clocks and clustering reads is the slow part and needs nothing shared.
            batch.assign(shard.queue.begin(), shard.queue.end());
            shard.queue.clear();
            shard.has_room.notify_all();
        }

        for (const TagRead& read : batch) {
            if (known_tags_.find(read.tag) == known_tags_.end()) {
                ++shard.unknown_tag;
                continue;
            }
            CorrectedRead corrected;
            corrected.tag = read.tag;
            corrected.mat = read.mat;
            corrected.rssi_dbm = read.rssi_dbm;
            corrected.antenna = read.antenna;
            const auto clock = clocks_.find(read.mat);
            corrected.time_of_day =
                clock != clocks_.end() ? clock->second.correct(read.device_time) : read.device_time;
            shard.collector.add(corrected);
            ++shard.accepted;
        }
        batch.clear();
    }
}

std::unordered_map<TagId, std::vector<Split>> IngestPipeline::finish() {
    if (!finished_) {
        for (auto& shard : shards_) {
            {
                const std::lock_guard<std::mutex> lock(shard->mutex);
                shard->closed = true;
            }
            shard->has_work.notify_all();
        }
        for (std::jthread& thread : threads_) {
            if (thread.joinable()) {
                thread.join();
            }
        }
        for (auto& shard : shards_) {
            shard->collector.flush();
        }
        finished_ = true;
    }

    std::unordered_map<TagId, std::vector<Split>> merged;
    for (const auto& shard : shards_) {
        for (const auto& [tag, splits] : shard->collector.by_tag()) {
            // A tag only ever lands on one shard, so there is nothing to interleave here.
            merged[tag] = splits;
        }
    }
    return merged;
}

PipelineStats IngestPipeline::stats() const {
    PipelineStats stats;
    for (const auto& shard : shards_) {
        const std::lock_guard<std::mutex> lock(shard->mutex);
        stats.reads_accepted += shard->accepted;
        stats.reads_unknown_tag += shard->unknown_tag;
        stats.reads_unknown_mat += shard->collector.unknown_mat_reads();
        stats.crossings += shard->collector.crossings();
        stats.late_reads += shard->collector.late_reads();
        stats.deepest_queue = std::max(stats.deepest_queue, shard->deepest);
    }
    stats.back_pressure_waits = back_pressure_waits_.load(std::memory_order_relaxed);
    return stats;
}

std::vector<MatId> IngestPipeline::untrusted_mats() const {
    std::vector<MatId> untrusted;
    for (const Mat& mat : course_->mats) {
        const auto clock = clocks_.find(mat.id);
        if (clock != clocks_.end() && !clock->second.trustworthy()) {
            untrusted.push_back(mat.id);
        }
    }
    return untrusted;
}

}  // namespace rt
