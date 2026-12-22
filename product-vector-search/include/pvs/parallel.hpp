#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <exception>
#include <mutex>
#include <thread>
#include <vector>

namespace pvs {

/// Calls fn(index, worker) once for every index in [begin, end). Workers take small batches from a
/// shared counter, so uneven work balances itself. The first exception is rethrown to the caller.
template <typename Fn>
void parallel_for(std::size_t begin, std::size_t end, unsigned threads, Fn&& fn,
                  std::size_t batch = 64) {
    threads = std::max(1U, threads);
    if (threads == 1) {
        for (std::size_t i = begin; i < end; ++i) {
            fn(i, 0U);
        }
        return;
    }
    std::atomic<std::size_t> next{begin};
    std::mutex error_mutex;
    std::exception_ptr error;
    {
        std::vector<std::jthread> workers;
        workers.reserve(threads);
        for (unsigned worker = 0; worker < threads; ++worker) {
            workers.emplace_back([&, worker] {
                try {
                    while (true) {
                        const std::size_t first = next.fetch_add(batch);
                        if (first >= end) {
                            return;
                        }
                        for (std::size_t i = first; i < std::min(end, first + batch); ++i) {
                            fn(i, worker);
                        }
                    }
                } catch (...) {
                    next.store(end);
                    const std::scoped_lock lock(error_mutex);
                    if (!error) {
                        error = std::current_exception();
                    }
                }
            });
        }
    }
    if (error) {
        std::rethrow_exception(error);
    }
}

}  // namespace pvs
