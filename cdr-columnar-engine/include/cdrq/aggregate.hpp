// Grouped aggregation with three strategies chosen at plan time:
//   single group  - no GROUP BY; one set of accumulators
//   dense array   - one low-cardinality key (dictionary code, HOUR, WEEKDAY): slot = key + 1
//   hash table    - anything else: composite key of up to 8 values plus a null mask
// Each worker thread owns a GroupTable; tables are merged after the parallel scan.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "cdrq/plan.hpp"
#include "cdrq/table.hpp"

namespace cdrq {

struct AggSlot {
    std::int64_t count = 0;
    std::int64_t isum = 0;
    double dsum = 0;
    std::int64_t imin = 0;
    std::int64_t imax = 0;
    double dmin = 0;
    double dmax = 0;
    bool overflow = false;
    std::unordered_set<std::int64_t> distinct;
};

struct GroupKey {
    std::array<std::int64_t, 8> values{};
    std::uint8_t nulls = 0;
    bool operator==(const GroupKey& o) const noexcept {
        return nulls == o.nulls && values == o.values;
    }
};

struct GroupKeyHash {
    std::size_t operator()(const GroupKey& k) const noexcept;
};

class GroupTable {
  public:
    enum class Strategy : std::uint8_t { Single, Dense, Hash };

    GroupTable(const BoundQuery& query, const Table& table, std::size_t dense_limit);

    /// Accumulates the selected rows of one segment.
    void consume(const Segment& segment, const std::vector<std::uint32_t>& sel);
    /// Folds another table (built by another thread) into this one.
    void merge(const GroupTable& other);
    /// Rows of [keys..., aggregates...] values. Throws QueryError on SUM overflow.
    [[nodiscard]] std::vector<std::vector<Value>> finish() const;

    [[nodiscard]] std::size_t groups() const noexcept;
    [[nodiscard]] Strategy strategy() const noexcept { return strategy_; }
    [[nodiscard]] std::string describe() const;

  private:
    std::uint32_t slot_for(const GroupKey& key);
    void update(AggSlot& slot, const BoundAggregate& agg, const ColumnChunk* chunk,
                std::uint32_t row);
    static void merge_slot(AggSlot& into, const AggSlot& from, const BoundAggregate& agg);
    [[nodiscard]] Value key_value(const GroupKey& key, std::size_t k) const;
    [[nodiscard]] Value agg_value(const AggSlot& slot, const BoundAggregate& agg) const;

    const BoundQuery* query_;
    const Table* table_;
    Strategy strategy_;
    std::size_t dense_size_ = 0;
    std::vector<std::uint8_t> dense_seen_;
    std::unordered_map<GroupKey, std::uint32_t, GroupKeyHash> index_;
    std::vector<GroupKey> keys_;
    std::vector<AggSlot> slots_;  // groups x aggregates, row-major
    std::vector<std::uint32_t> gids_;
};

}  // namespace cdrq
