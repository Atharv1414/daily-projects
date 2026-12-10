#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <span>
#include <string>
#include <vector>

#include "bmm/constellation.hpp"
#include "bmm/core.hpp"

namespace bmm {

struct TrackInfo {
    std::string isrc;  ///< International Standard Recording Code: one per recording
    std::string title;
    std::string artist;
    std::uint32_t frames = 0;
    friend bool operator==(const TrackInfo&, const TrackInfo&) = default;
};

/// Where a hash occurs: track and frame packed into 32 bits.
class Posting {
  public:
    static constexpr std::uint32_t kFrameBits = 16;  ///< up to 35 minutes per recording
    static constexpr std::uint32_t kMaxFrames = 1U << kFrameBits;
    static constexpr std::uint32_t kMaxTracks = 1U << (32U - kFrameBits);

    Posting() = default;
    Posting(std::uint32_t track, std::uint32_t frame) : packed_((track << kFrameBits) | frame) {}
    explicit Posting(std::uint32_t packed) : packed_(packed) {}
    [[nodiscard]] std::uint32_t track() const { return packed_ >> kFrameBits; }
    [[nodiscard]] std::uint32_t frame() const { return packed_ & (kMaxFrames - 1U); }
    [[nodiscard]] std::uint32_t packed() const { return packed_; }

  private:
    std::uint32_t packed_ = 0;
};

/// Immutable inverted index from landmark hash to postings. Postings are sorted by hash; the top
/// 16 bits select a range through a directory and the low 8 bits are kept per posting, so an
/// entry costs 5 bytes and a lookup is one array read and a short binary search. Being immutable,
/// it can be read from any number of threads without locks.
class FingerprintIndex {
  public:
    /// `audio(i)` is called once per track, possibly from several threads at once.
    [[nodiscard]] static Result<FingerprintIndex> build(
        std::vector<TrackInfo> tracks, const std::function<Samples(std::size_t)>& audio,
        unsigned threads);
    [[nodiscard]] static Result<FingerprintIndex> build_from_landmarks(
        std::vector<TrackInfo> tracks, std::span<const std::vector<Landmark>> landmarks);

    [[nodiscard]] std::span<const Posting> find(std::uint32_t hash) const;
    [[nodiscard]] const std::vector<TrackInfo>& tracks() const { return tracks_; }
    [[nodiscard]] std::size_t postings() const { return postings_.size(); }
    [[nodiscard]] std::size_t memory_bytes() const;

    [[nodiscard]] std::vector<unsigned char> serialise() const;
    [[nodiscard]] static Result<FingerprintIndex> deserialise(std::span<const unsigned char> bytes);
    /// Writes to a temporary file and renames it, so a reader never sees half an index.
    [[nodiscard]] Result<std::size_t> save(const std::filesystem::path& path) const;
    [[nodiscard]] static Result<FingerprintIndex> load(const std::filesystem::path& path);

  private:
    FingerprintIndex() = default;

    std::vector<TrackInfo> tracks_;
    std::vector<std::uint32_t> directory_;  ///< 65,537 offsets into the arrays below
    std::vector<std::uint8_t> low_bits_;
    std::vector<Posting> postings_;
};

}  // namespace bmm
