#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <numbers>
#include <string>
#include <utility>
#include <variant>
#include <vector>

namespace bmm {

/// Everything is analysed at 8 kHz mono. Melody, bass and voice sit below 4 kHz, and that band
/// survives FM, AM, phone recordings and low-bitrate streams.
inline constexpr std::uint32_t kSampleRate = 8000;
inline constexpr std::size_t kFrameSize = 1024;  ///< 128 ms analysis window
inline constexpr std::size_t kHop = 256;         ///< 32 ms between frames
inline constexpr std::size_t kBins = kFrameSize / 2;
inline constexpr double kFramesPerSecond = static_cast<double>(kSampleRate) / kHop;
inline constexpr double kPi = std::numbers::pi;

using Samples = std::vector<float>;

struct Error {
    std::string message;
};

/// A value or an explanation. Used for everything that depends on files or user input.
template <typename T>
class [[nodiscard]] Result {
  public:
    Result(T value) : state_(std::move(value)) {}      // NOLINT: implicit by design
    Result(Error error) : state_(std::move(error)) {}  // NOLINT

    [[nodiscard]] bool ok() const { return std::holds_alternative<T>(state_); }
    explicit operator bool() const { return ok(); }
    [[nodiscard]] const T& value() const& { return std::get<T>(state_); }
    [[nodiscard]] T&& value() && { return std::get<T>(std::move(state_)); }
    [[nodiscard]] const std::string& error() const { return std::get<Error>(state_).message; }

  private:
    std::variant<T, Error> state_;
};

[[nodiscard]] constexpr double frames_to_seconds(double frames) {
    return frames / kFramesPerSecond;
}
[[nodiscard]] constexpr double seconds_to_frames(double seconds) {
    return seconds * kFramesPerSecond;
}
[[nodiscard]] constexpr std::size_t seconds_to_samples(double seconds) {
    return static_cast<std::size_t>(seconds * kSampleRate);
}

/// 3725.4 -> "01:02:05"
[[nodiscard]] std::string clock_time(double seconds);
/// 1234567 pence -> "£12,345.67"
[[nodiscard]] std::string pounds(std::int64_t pence);
/// Quotes a field only when it needs it (RFC 4180).
[[nodiscard]] std::string csv_field(const std::string& text);

/// CRC-32 (IEEE), used to detect a truncated or corrupted index file.
[[nodiscard]] std::uint32_t crc32(const unsigned char* data, std::size_t size);

/// Runs body(0) .. body(n - 1) on up to `threads` std::jthreads. Work is handed out one item at a
/// time. The first exception stops new work and is rethrown to the caller.
void parallel_for(std::size_t n, unsigned threads, const std::function<void(std::size_t)>& body);

}  // namespace bmm
