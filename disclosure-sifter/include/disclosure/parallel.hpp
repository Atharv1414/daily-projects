#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <exception>
#include <mutex>
#include <thread>
#include <vector>

namespace disclosure {

/// Calls `work(i)` for every i below `count`, sharing blocks of indexes between threads.
/// Use a block of 1 when there are few, heavy items.
///
/// `work` must only write to its own slot, so results never depend on the number of threads.
/// The first exception stops the remaining work and is thrown again here.
template <typename Work>
void parallel_for(std::size_t count, unsigned threads, Work&& work, std::size_t block = 64) {
    const auto crew = std::min<std::size_t>(std::max(1U, threads), count / block + 1);
    if (crew <= 1) {
        for (std::size_t i = 0; i < count; ++i) work(i);
        return;
    }
    std::atomic<std::size_t> next{0};
    std::exception_ptr problem;
    std::mutex problem_mutex;
    {
        std::vector<std::jthread> pool;
        pool.reserve(crew);
        for (std::size_t t = 0; t < crew; ++t) {
            pool.emplace_back([&] {
                try {
                    while (true) {
                        const auto begin = next.fetch_add(block, std::memory_order_relaxed);
                        if (begin >= count) return;
                        for (auto i = begin; i < std::min(count, begin + block); ++i) work(i);
                    }
                } catch (...) {
                    const std::scoped_lock lock{problem_mutex};
                    if (!problem) problem = std::current_exception();
                    next.store(count, std::memory_order_relaxed);
                }
            });
        }
    }  // every thread has joined here
    if (problem) std::rethrow_exception(problem);
}

}  // namespace disclosure
