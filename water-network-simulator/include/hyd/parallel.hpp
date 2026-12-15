#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <exception>
#include <mutex>
#include <thread>
#include <vector>

namespace hyd {

[[nodiscard]] inline std::size_t default_threads() {
    return std::max<std::size_t>(1, std::thread::hardware_concurrency());
}

/// Runs body(context, i) for i in [0, count). Each thread makes its own context (a solver with its
/// own workspace), and items are handed out one at a time because scenario costs vary. The first
/// exception stops the remaining work and is rethrown here.
template <typename MakeContext, typename Body>
void parallel_for(std::size_t count, std::size_t threads, MakeContext make_context, Body body) {
    std::atomic<std::size_t> next{0};
    std::exception_ptr failure;
    std::mutex failure_mutex;
    const auto work = [&] {
        try {
            auto context = make_context();
            for (auto i = next.fetch_add(1); i < count; i = next.fetch_add(1)) body(context, i);
        } catch (...) {
            next.store(count);
            const std::scoped_lock lock(failure_mutex);
            if (!failure) failure = std::current_exception();
        }
    };
    threads = std::clamp<std::size_t>(threads, 1, std::max<std::size_t>(count, 1));
    {
        std::vector<std::thread> pool;
        struct Joiner {  // joins even if starting a later thread throws
            std::vector<std::thread>& threads;
            ~Joiner() {
                for (auto& t : threads) t.join();
            }
        } joiner{pool};
        for (std::size_t t = 1; t < threads; ++t) pool.emplace_back(work);
        work();
    }
    if (failure) std::rethrow_exception(failure);
}

}  // namespace hyd
