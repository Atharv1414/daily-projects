#include "rt/crossings.hpp"

#include <algorithm>
#include <vector>

namespace rt {

CrossingCollector::CrossingCollector(const Course& course) : course_(&course) {}

std::vector<Split> CrossingCollector::add(const CorrectedRead& read) {
    ++reads_seen_;
    const Mat* mat = course_->find(read.mat);
    if (mat == nullptr) {
        ++unknown_mat_reads_;
        return {};
    }

    const Key key{read.tag, read.mat};
    if (const auto closed = closed_until_.find(key);
        closed != closed_until_.end() && read.time_of_day <= closed->second) {
        // The crossing this read belongs to has already been published. Taking it now would
        // either move a published time or invent a second crossing; counting it is all that is
        // useful, and a high count means the re-read window is too short for this mat.
        ++late_reads_;
        return {};
    }

    std::vector<Split> finished;
    auto open = open_.find(key);
    if (open != open_.end()) {
        Cluster& cluster = open->second;
        if (read.time_of_day > cluster.last_time + mat->reread_window) {
            finished.push_back(close(key, cluster));
            open_.erase(open);
            open = open_.end();
        } else {
            cluster.first_time = std::min(cluster.first_time, read.time_of_day);
            cluster.last_time = std::max(cluster.last_time, read.time_of_day);
            cluster.best_rssi_dbm = std::max(cluster.best_rssi_dbm, read.rssi_dbm);
            ++cluster.reads;
            return finished;
        }
    }

    Cluster fresh;
    fresh.first_time = read.time_of_day;
    fresh.last_time = read.time_of_day;
    fresh.best_rssi_dbm = read.rssi_dbm;
    fresh.reads = 1;
    open_.emplace(key, fresh);
    return finished;
}

std::vector<Split> CrossingCollector::flush() {
    std::vector<Split> finished;
    finished.reserve(open_.size());
    for (const auto& [key, cluster] : open_) {
        finished.push_back(close(key, cluster));
    }
    open_.clear();
    std::sort(finished.begin(), finished.end(), [](const Split& left, const Split& right) {
        return left.time_of_day < right.time_of_day;
    });
    return finished;
}

Split CrossingCollector::close(const Key& key, const Cluster& cluster) {
    Split split;
    split.mat = key.mat;
    // The line is crossed at the front of the cluster. The strongest read comes a moment later,
    // when the chip is directly over the antenna, so taking the strongest read's time would add
    // a stride to everyone's result.
    split.time_of_day = cluster.first_time;
    split.source = SplitSource::Measured;
    split.reads = cluster.reads;
    split.best_rssi_dbm = cluster.best_rssi_dbm;

    const Mat* mat = course_->find(key.mat);
    const Millis window = mat != nullptr ? mat->reread_window : 0;
    closed_until_[key] = cluster.last_time + window;
    ++crossings_;
    record(split, key.tag);
    return split;
}

void CrossingCollector::record(const Split& split, TagId tag) {
    std::vector<Split>& splits = by_tag_[tag];
    const auto position = std::lower_bound(
        splits.begin(), splits.end(), split.time_of_day,
        [](const Split& candidate, Millis time) { return candidate.time_of_day < time; });
    splits.insert(position, split);
}

}  // namespace rt
