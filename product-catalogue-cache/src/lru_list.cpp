#include "pcc/lru_list.hpp"

namespace pcc {

bool LruList::push_front(Key key) {
    if (index_.contains(key)) {
        return false;
    }
    order_.push_front(key);
    index_.emplace(key, order_.begin());
    return true;
}

bool LruList::touch(Key key) {
    const auto it = index_.find(key);
    if (it == index_.end()) {
        return false;
    }
    order_.splice(order_.begin(), order_, it->second);
    return true;
}

bool LruList::erase(Key key) {
    const auto it = index_.find(key);
    if (it == index_.end()) {
        return false;
    }
    order_.erase(it->second);
    index_.erase(it);
    return true;
}

std::optional<Key> LruList::pop_back() {
    if (order_.empty()) {
        return std::nullopt;
    }
    const Key key = order_.back();
    order_.pop_back();
    index_.erase(key);
    return key;
}

std::optional<Key> LruList::back() const {
    if (order_.empty()) {
        return std::nullopt;
    }
    return order_.back();
}

std::optional<Key> LruList::front() const {
    if (order_.empty()) {
        return std::nullopt;
    }
    return order_.front();
}

}  // namespace pcc
