#include "cat/thread_pool.hpp"

namespace cat {

namespace {
thread_local const ThreadPool* tls_pool = nullptr;
thread_local std::size_t tls_index = 0;
}  // namespace

ThreadPool::ThreadPool(unsigned threads) {
    const std::size_t n = threads == 0 ? 1 : threads;
    queues_.reserve(n);
    for (std::size_t i = 0; i < n; ++i) queues_.push_back(std::make_unique<Queue>());
    workers_.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        workers_.emplace_back([this, i](std::stop_token stop) { run(std::move(stop), i); });
    }
}

void ThreadPool::submit(Task task) {
    const std::size_t index =
        tls_pool == this ? tls_index : next_.fetch_add(1, std::memory_order_relaxed) % size();
    // Count first: a worker may then briefly find nothing to take, but the counter can
    // never go below zero.
    queued_.fetch_add(1, std::memory_order_release);
    {
        const std::lock_guard lock(queues_[index]->mutex);
        queues_[index]->tasks.push_back(std::move(task));
    }
    // Taking the wake mutex orders this notify after any worker's predicate check, so a
    // worker can't miss the wake-up between checking and sleeping.
    {
        const std::lock_guard lock(wake_mutex_);
    }
    wake_.notify_one();
}

std::optional<ThreadPool::Task> ThreadPool::take(std::size_t index) {
    {
        Queue& own = *queues_[index];
        const std::lock_guard lock(own.mutex);
        if (!own.tasks.empty()) {
            Task t = std::move(own.tasks.back());
            own.tasks.pop_back();
            return t;
        }
    }
    for (std::size_t k = 1; k < size(); ++k) {
        Queue& victim = *queues_[(index + k) % size()];
        const std::lock_guard lock(victim.mutex);
        if (!victim.tasks.empty()) {
            Task t = std::move(victim.tasks.front());
            victim.tasks.pop_front();
            steals_.fetch_add(1, std::memory_order_relaxed);
            return t;
        }
    }
    return std::nullopt;
}

void ThreadPool::run(std::stop_token stop, std::size_t index) {
    tls_pool = this;
    tls_index = index;
    while (!stop.stop_requested()) {
        if (auto task = take(index)) {
            queued_.fetch_sub(1, std::memory_order_acq_rel);
            (*task)();
            continue;
        }
        std::unique_lock lock(wake_mutex_);
        wake_.wait(lock, stop, [this] { return queued_.load(std::memory_order_acquire) > 0; });
    }
}

}  // namespace cat
