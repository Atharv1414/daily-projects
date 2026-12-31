#pragma once

/// A minimal parallel-for over std::jthread. Encoding one stripe is a tight loop
/// over bytes; encoding a 4 GB programme is hundreds of independent stripes, so the
/// work is split by stripe and nothing needs a lock.

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <functional>
#include <thread>
#include <vector>

namespace vault {

/// Calls `body(i)` for every i in [0, count), on up to `threads` worker threads.
/// With one thread it runs inline, which keeps sanitizer builds easy to read.
inline void parallel_for(std::size_t count, std::size_t threads,
                         const std::function<void(std::size_t)>& body) {
    if (count == 0) {
        return;
    }
    const std::size_t hardware = std::max<std::size_t>(1, std::thread::hardware_concurrency());
    const std::size_t workers = std::min({count, threads == 0 ? hardware : threads, hardware * 4});
    if (workers <= 1) {
        for (std::size_t i = 0; i < count; ++i) {
            body(i);
        }
        return;
    }
    std::atomic<std::size_t> next{0};
    std::vector<std::jthread> pool;
    pool.reserve(workers);
    for (std::size_t w = 0; w < workers; ++w) {
        pool.emplace_back([&next, count, &body] {
            for (;;) {
                const std::size_t i = next.fetch_add(1, std::memory_order_relaxed);
                if (i >= count) {
                    return;
                }
                body(i);
            }
        });
    }
}

}  // namespace vault
