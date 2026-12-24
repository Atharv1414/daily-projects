#pragma once

#include <atomic>
#include <cstddef>
#include <exception>
#include <mutex>
#include <thread>
#include <vector>

namespace sbr {

/// Calls work(i) for every i below `count` on up to `threads` threads. The first exception stops
/// the rest and is thrown again here.
template <class Work>
void parallel_for(std::size_t count, unsigned threads, Work&& work) {
    std::atomic<std::size_t> next{0};
    std::exception_ptr failure;
    std::mutex failure_mutex;
    const auto run = [&] {
        for (std::size_t i = next.fetch_add(1); i < count; i = next.fetch_add(1)) {
            try {
                work(i);
            } catch (...) {
                const std::scoped_lock lock(failure_mutex);
                if (!failure) failure = std::current_exception();
                next.store(count);
            }
        }
    };
    {
        std::vector<std::thread> pool;
        struct Joiner {
            std::vector<std::thread>& pool;
            ~Joiner() {
                for (std::thread& t : pool) t.join();
            }
        } joiner{pool};
        for (unsigned t = 1; t < threads && t < count; ++t) pool.emplace_back(run);
        run();
    }
    if (failure) std::rethrow_exception(failure);
}

}  // namespace sbr
