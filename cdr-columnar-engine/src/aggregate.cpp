#include "cdrq/aggregate.hpp"

#include <algorithm>
#include <bit>
#include <limits>

namespace cdrq {

namespace {

std::int64_t double_key(double d) noexcept {
    return std::bit_cast<std::int64_t>(d == 0.0 ? 0.0 : d);  // fold -0.0 into 0.0
}

/// Reads a group/aggregate input as a 64-bit value (codes, ints or double bits).
std::int64_t raw_value(const BoundScalar& s, const ColumnChunk& c, std::uint32_t r) noexcept {
    switch (s.source_type) {
        case ColumnType::String:
            return static_cast<std::int64_t>(c.codes[r]);
        case ColumnType::Float64:
            return double_key(c.doubles[r]);
        default:
            return apply_scalar(s.fn, c.ints[r]);
    }
}

}  // namespace

std::size_t GroupKeyHash::operator()(const GroupKey& k) const noexcept {
    std::uint64_t h = 0x9E3779B97F4A7C15ULL ^ k.nulls;
    for (const std::int64_t v : k.values) {
        h ^= static_cast<std::uint64_t>(v) + 0x9E3779B97F4A7C15ULL + (h << 6U) + (h >> 2U);
        h *= 0xBF58476D1CE4E5B9ULL;
    }
    return static_cast<std::size_t>(h ^ (h >> 31U));
}

GroupTable::GroupTable(const BoundQuery& query, const Table& table, std::size_t dense_limit)
    : query_(&query), table_(&table), strategy_(Strategy::Hash) {
    if (query.keys.empty()) {
        strategy_ = Strategy::Single;
        slots_.resize(query.aggregates.size());
        keys_.emplace_back();
        return;
    }
    if (query.keys.size() == 1) {
        const BoundScalar& k = query.keys[0];
        std::size_t domain = 0;
        if (k.source_type == ColumnType::String) {
            domain = table.dictionary(k.column).size();
        } else if (k.fn == ScalarFn::Hour) {
            domain = 24;
        } else if (k.fn == ScalarFn::Weekday) {
            domain = 8;
        }
        if (domain > 0 && domain + 1 <= dense_limit) {
            strategy_ = Strategy::Dense;
            dense_size_ = domain + 1;  // slot 0 holds NULL
            dense_seen_.assign(dense_size_, 0);
            slots_.resize(dense_size_ * query.aggregates.size());
        }
    }
}

std::size_t GroupTable::groups() const noexcept {
    switch (strategy_) {
        case Strategy::Single:
            return 1;
        case Strategy::Dense: {
            std::size_t n = 0;
            for (const std::uint8_t s : dense_seen_) {
                n += s;
            }
            return n;
        }
        case Strategy::Hash:
            return keys_.size();
    }
    return 0;
}

std::string GroupTable::describe() const {
    switch (strategy_) {
        case Strategy::Single:
            return "single group";
        case Strategy::Dense:
            return "dense array on " + query_->keys[0].label + " (" + std::to_string(dense_size_) +
                   " slots)";
        case Strategy::Hash:
            return "hash table on " + std::to_string(query_->keys.size()) + " key(s)";
    }
    return "?";
}

std::uint32_t GroupTable::slot_for(const GroupKey& key) {
    const auto [it, inserted] = index_.try_emplace(key, static_cast<std::uint32_t>(keys_.size()));
    if (inserted) {
        keys_.push_back(key);
        slots_.resize(keys_.size() * query_->aggregates.size());
    }
    return it->second;
}

void GroupTable::update(AggSlot& slot, const BoundAggregate& agg, const ColumnChunk* chunk,
                        std::uint32_t r) {
    if (agg.fn == AggFn::CountStar) {
        ++slot.count;
        return;
    }
    if (chunk->valid[r] == 0U) {
        return;  // aggregates ignore NULL inputs
    }
    const ColumnType t = agg.arg.source_type;
    switch (agg.fn) {
        case AggFn::Count:
            ++slot.count;
            return;
        case AggFn::CountDistinct:
            slot.distinct.insert(raw_value(agg.arg, *chunk, r));
            return;
        case AggFn::Sum:
        case AggFn::Avg:
            if (t == ColumnType::Float64) {
                slot.dsum += chunk->doubles[r];
            } else {
                slot.overflow |= __builtin_add_overflow(slot.isum, chunk->ints[r], &slot.isum);
            }
            ++slot.count;
            return;
        case AggFn::Min:
        case AggFn::Max: {
            const bool is_min = agg.fn == AggFn::Min;
            if (t == ColumnType::Float64) {
                const double v = chunk->doubles[r];
                if (slot.count == 0 || (is_min ? v < slot.dmin : v > slot.dmax)) {
                    (is_min ? slot.dmin : slot.dmax) = v;
                }
            } else {
                const std::int64_t v = apply_scalar(agg.arg.fn, chunk->ints[r]);
                if (slot.count == 0 || (is_min ? v < slot.imin : v > slot.imax)) {
                    (is_min ? slot.imin : slot.imax) = v;
                }
            }
            ++slot.count;
            return;
        }
        case AggFn::CountStar:
            return;
    }
}

void GroupTable::consume(const Segment& segment, const std::vector<std::uint32_t>& sel) {
    const std::size_t naggs = query_->aggregates.size();
    gids_.resize(sel.size());
    switch (strategy_) {
        case Strategy::Single:
            std::fill(gids_.begin(), gids_.end(), 0U);
            break;
        case Strategy::Dense: {
            const BoundScalar& k = query_->keys[0];
            const ColumnChunk& c = segment.columns[k.column];
            for (std::size_t i = 0; i < sel.size(); ++i) {
                const std::uint32_t r = sel[i];
                const auto slot =
                    c.valid[r] == 0U ? 0U : static_cast<std::uint32_t>(raw_value(k, c, r) + 1);
                gids_[i] = slot;
                dense_seen_[slot] = 1;
            }
            break;
        }
        case Strategy::Hash: {
            for (std::size_t i = 0; i < sel.size(); ++i) {
                GroupKey key;
                for (std::size_t k = 0; k < query_->keys.size(); ++k) {
                    const BoundScalar& ks = query_->keys[k];
                    const ColumnChunk& c = segment.columns[ks.column];
                    if (c.valid[sel[i]] == 0U) {
                        key.nulls = static_cast<std::uint8_t>(key.nulls | (1U << k));
                    } else {
                        key.values[k] = raw_value(ks, c, sel[i]);
                    }
                }
                gids_[i] = slot_for(key);
            }
            break;
        }
    }
    // Column-at-a-time update: one aggregate over the whole batch before the next.
    for (std::size_t a = 0; a < naggs; ++a) {
        const BoundAggregate& agg = query_->aggregates[a];
        const ColumnChunk* chunk =
            agg.fn == AggFn::CountStar ? nullptr : &segment.columns[agg.arg.column];
        for (std::size_t i = 0; i < sel.size(); ++i) {
            update(slots_[gids_[i] * naggs + a], agg, chunk, sel[i]);
        }
    }
}

void GroupTable::merge_slot(AggSlot& into, const AggSlot& from, const BoundAggregate& agg) {
    if (from.count == 0 && from.distinct.empty()) {
        return;
    }
    if (agg.fn == AggFn::Min || agg.fn == AggFn::Max) {
        const bool is_min = agg.fn == AggFn::Min;
        if (into.count == 0) {
            into.imin = from.imin;
            into.imax = from.imax;
            into.dmin = from.dmin;
            into.dmax = from.dmax;
        } else if (is_min) {
            into.imin = std::min(into.imin, from.imin);
            into.dmin = std::min(into.dmin, from.dmin);
        } else {
            into.imax = std::max(into.imax, from.imax);
            into.dmax = std::max(into.dmax, from.dmax);
        }
    }
    into.overflow |= from.overflow || __builtin_add_overflow(into.isum, from.isum, &into.isum);
    into.dsum += from.dsum;
    into.count += from.count;
    into.distinct.insert(from.distinct.begin(), from.distinct.end());
}

void GroupTable::merge(const GroupTable& other) {
    const std::size_t naggs = query_->aggregates.size();
    if (strategy_ == Strategy::Hash) {
        for (std::size_t g = 0; g < other.keys_.size(); ++g) {
            const std::uint32_t mine = slot_for(other.keys_[g]);
            for (std::size_t a = 0; a < naggs; ++a) {
                merge_slot(slots_[mine * naggs + a], other.slots_[g * naggs + a],
                           query_->aggregates[a]);
            }
        }
        return;
    }
    for (std::size_t g = 0; g < other.slots_.size() / std::max<std::size_t>(naggs, 1); ++g) {
        for (std::size_t a = 0; a < naggs; ++a) {
            merge_slot(slots_[g * naggs + a], other.slots_[g * naggs + a], query_->aggregates[a]);
        }
    }
    for (std::size_t i = 0; i < dense_seen_.size(); ++i) {
        dense_seen_[i] = static_cast<std::uint8_t>(dense_seen_[i] | other.dense_seen_[i]);
    }
}

Value GroupTable::key_value(const GroupKey& key, std::size_t k) const {
    if ((key.nulls >> k) & 1U) {
        return std::monostate{};
    }
    const BoundScalar& s = query_->keys[k];
    const std::int64_t v = key.values[k];
    switch (s.source_type) {
        case ColumnType::String:
            return table_->dictionary(s.column).at(static_cast<std::uint32_t>(v));
        case ColumnType::Float64:
            return std::bit_cast<double>(v);
        default:
            return v;
    }
}

Value GroupTable::agg_value(const AggSlot& slot, const BoundAggregate& agg) const {
    const bool is_float = agg.arg.source_type == ColumnType::Float64;
    switch (agg.fn) {
        case AggFn::CountStar:
        case AggFn::Count:
            return slot.count;
        case AggFn::CountDistinct:
            return static_cast<std::int64_t>(slot.distinct.size());
        case AggFn::Sum:
            if (slot.count == 0) {
                return std::monostate{};
            }
            if (!is_float && slot.overflow) {
                throw QueryError("SUM(" + agg.arg.label + ") overflowed 64-bit integers");
            }
            return is_float ? Value{slot.dsum} : Value{slot.isum};
        case AggFn::Avg:
            if (slot.count == 0) {
                return std::monostate{};
            }
            if (!is_float && slot.overflow) {
                throw QueryError("AVG(" + agg.arg.label + ") overflowed 64-bit integers");
            }
            return (is_float ? slot.dsum : static_cast<double>(slot.isum)) /
                   static_cast<double>(slot.count);
        case AggFn::Min:
        case AggFn::Max: {
            if (slot.count == 0) {
                return std::monostate{};
            }
            const bool is_min = agg.fn == AggFn::Min;
            if (is_float) {
                return is_min ? slot.dmin : slot.dmax;
            }
            return is_min ? slot.imin : slot.imax;
        }
    }
    return std::monostate{};
}

std::vector<std::vector<Value>> GroupTable::finish() const {
    const std::size_t naggs = query_->aggregates.size();
    std::vector<std::vector<Value>> rows;
    const auto emit = [&](const GroupKey* key, std::size_t g) {
        std::vector<Value> row;
        row.reserve(query_->keys.size() + naggs);
        for (std::size_t k = 0; k < query_->keys.size(); ++k) {
            row.push_back(key_value(*key, k));
        }
        for (std::size_t a = 0; a < naggs; ++a) {
            row.push_back(agg_value(slots_[g * naggs + a], query_->aggregates[a]));
        }
        rows.push_back(std::move(row));
    };
    switch (strategy_) {
        case Strategy::Single:
            emit(&keys_[0], 0);
            break;
        case Strategy::Dense:
            for (std::size_t slot = 0; slot < dense_size_; ++slot) {
                if (dense_seen_[slot] == 0U) {
                    continue;
                }
                GroupKey key;
                if (slot == 0) {
                    key.nulls = 1;
                } else {
                    key.values[0] = static_cast<std::int64_t>(slot) - 1;
                }
                emit(&key, slot);
            }
            break;
        case Strategy::Hash:
            for (std::size_t g = 0; g < keys_.size(); ++g) {
                emit(&keys_[g], g);
            }
            break;
    }
    return rows;
}

}  // namespace cdrq
