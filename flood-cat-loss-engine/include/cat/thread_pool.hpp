#pragma once

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <deque>
#include <exception>
#include <functional>
#include <latch>
#include <memory>
#include <mutex>
#include <optional>
#include <stop_token>
#include <thread>
#include <vector>

namespace cat {

/// A work-stealing thread pool. Each worker owns a deque: it pushes and pops its own work
/// at the back (LIFO, warm cache) and, when empty, steals from the front of another
/// worker's deque (FIFO, the oldest and usually biggest work). Tasks submitted from outside
/// are dealt round-robin.
class ThreadPool {
  public:
    using Task = std::function<void()>;

    explicit ThreadPool(unsigned threads = std::thread::hardware_concurrency());
    ~ThreadPool() = default;  // jthreads ask to stop and join; queues outlive them
    ThreadPool(const ThreadPool&) = delete;
    ThreadPool& operator=(const ThreadPool&) = delete;

    void submit(Task task);
    [[nodiscard]] std::size_t size() const noexcept { return queues_.size(); }
    [[nodiscard]] std::size_t steals() const noexcept { return steals_.load(); }

  private:
    struct Queue {
        std::mutex mutex;
        std::deque<Task> tasks;
    };

    void run(std::stop_token stop, std::size_t index);
    std::optional<Task> take(std::size_t index);

    // Order matters: members are destroyed bottom-up, so workers stop before queues go.
    std::vector<std::unique_ptr<Queue>> queues_;
    std::atomic<std::size_t> queued_{0};
    std::atomic<std::size_t> next_{0};
    std::atomic<std::size_t> steals_{0};
    std::mutex wake_mutex_;
    std::condition_variable_any wake_;
    std::vector<std::jthread> workers_;
};

/// Runs body(begin, end) over [0, n) in chunks of `grain`, waits for all of them and
/// rethrows the first exception any chunk threw. Must not be called from a pool worker.
template <typename Body>
void parallel_for(ThreadPool& pool, std::size_t n, std::size_t grain, Body&& body) {
    if (n == 0) return;
    if (grain == 0) grain = 1;
    const std::size_t chunks = (n + grain - 1) / grain;
    std::latch done(static_cast<std::ptrdiff_t>(chunks));
    std::mutex error_mutex;
    std::exception_ptr error;
    for (std::size_t c = 0; c < chunks; ++c) {
        const std::size_t begin = c * grain;
        const std::size_t end = begin + grain < n ? begin + grain : n;
        pool.submit([&, begin, end] {
            try {
                body(begin, end);
            } catch (...) {
                const std::lock_guard lock(error_mutex);
                if (!error) error = std::current_exception();
            }
            done.count_down();
        });
    }
    done.wait();
    if (error) std::rethrow_exception(error);
}

}  // namespace cat
