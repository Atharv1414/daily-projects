#include "pcc/timer_wheel.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <map>

#include "pcc/random.hpp"

namespace {

using pcc::TimerWheel;

TEST(TimerWheel, ExpiresExactlyAtDeadline) {
    TimerWheel wheel(1, 0);
    wheel.schedule(1, 50);
    EXPECT_TRUE(wheel.advance(49).empty());
    EXPECT_EQ(wheel.advance(50), std::vector<pcc::Key>{1});
    EXPECT_EQ(wheel.pending(), 0U);
}

TEST(TimerWheel, RoundsDeadlinesUpToTheTick) {
    TimerWheel wheel(10, 0);
    wheel.schedule(1, 15);  // tick 2 = 20 ms; never early
    EXPECT_TRUE(wheel.advance(19).empty());
    EXPECT_EQ(wheel.advance(20).size(), 1U);
}

TEST(TimerWheel, CancelledKeysNeverFire) {
    TimerWheel wheel(1, 0);
    wheel.schedule(1, 10);
    wheel.schedule(2, 10);
    EXPECT_TRUE(wheel.cancel(1));
    EXPECT_FALSE(wheel.cancel(1));
    EXPECT_EQ(wheel.advance(100), std::vector<pcc::Key>{2});
}

TEST(TimerWheel, RescheduleMovesTheDeadline) {
    TimerWheel wheel(1, 0);
    wheel.schedule(1, 10);
    wheel.schedule(1, 5'000);  // extended TTL
    EXPECT_TRUE(wheel.advance(4'999).empty());
    EXPECT_EQ(wheel.advance(5'000).size(), 1U);
}

TEST(TimerWheel, PastDeadlineFiresOnNextAdvance) {
    TimerWheel wheel(1, 1'000);
    wheel.schedule(9, 500);
    EXPECT_EQ(wheel.advance(1'000), std::vector<pcc::Key>{9});
}

TEST(TimerWheel, HandlesEveryLevelAndOverflow) {
    TimerWheel wheel(1, 0);
    const std::vector<std::uint64_t> deadlines{63,      64,         4'095,      4'096,     262'143,
                                               262'144, 16'777'215, 16'777'216, 40'000'000};
    for (std::size_t i = 0; i < deadlines.size(); ++i) {
        wheel.schedule(i, deadlines[i]);
    }
    for (std::size_t i = 0; i < deadlines.size(); ++i) {
        EXPECT_TRUE(wheel.advance(deadlines[i] - 1).empty()) << deadlines[i];
        EXPECT_EQ(wheel.advance(deadlines[i]), std::vector<pcc::Key>{i}) << deadlines[i];
    }
}

TEST(TimerWheel, MatchesAReferenceModelUnderRandomUse) {
    TimerWheel wheel(1, 0);
    std::map<pcc::Key, std::uint64_t> model;
    pcc::Rng rng(77);
    std::uint64_t now = 0;
    for (int step = 0; step < 3'000; ++step) {
        const pcc::Key key = rng.below(200);
        const auto action = rng.below(4);
        if (action < 2) {
            const std::uint64_t deadline = now + rng.below(action == 0 ? 100 : 20'000);
            wheel.schedule(key, deadline);
            model[key] = deadline;
        } else if (action == 2) {
            wheel.cancel(key);
            model.erase(key);
        } else {
            now += rng.below(500);
            auto fired = wheel.advance(now);
            std::vector<pcc::Key> expected;
            for (auto it = model.begin(); it != model.end();) {
                if (it->second <= now) {
                    expected.push_back(it->first);
                    it = model.erase(it);
                } else {
                    ++it;
                }
            }
            std::sort(fired.begin(), fired.end());
            ASSERT_EQ(fired, expected) << "at " << now;
        }
    }
}

TEST(TimerWheel, ZeroTickIsRejected) { EXPECT_THROW(TimerWheel(0, 0), std::invalid_argument); }

}  // namespace
