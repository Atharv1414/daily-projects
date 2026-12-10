#include "bmm/index.hpp"

#include <algorithm>
#include <fstream>
#include <iterator>
#include <string_view>
#include <system_error>

namespace bmm {
namespace {

constexpr std::uint32_t kLowBits = 8;
constexpr std::size_t kDirectorySize = (std::size_t{1} << (kHashBits - kLowBits)) + 1;
constexpr std::string_view kMagic = "BMMINDEX";
constexpr std::uint32_t kVersion = 1;

class Writer {
  public:
    void u32(std::uint32_t v) {
        for (unsigned i = 0; i < 4; ++i) {
            bytes.push_back(static_cast<unsigned char>((v >> (8U * i)) & 0xFFU));
        }
    }
    void text(std::string_view s) { bytes.insert(bytes.end(), s.begin(), s.end()); }
    void field(std::string_view s) {
        u32(static_cast<std::uint32_t>(s.size()));
        text(s);
    }
    std::vector<unsigned char> bytes;
};

/// Reads past the end return zero and set `ok` to false, so callers check once per section.
class Reader {
  public:
    explicit Reader(std::span<const unsigned char> bytes) : bytes_(bytes) {}
    std::uint32_t u32() {
        if (!has(4)) return 0;
        std::uint32_t v = 0;
        for (unsigned i = 0; i < 4; ++i) {
            v |= static_cast<std::uint32_t>(bytes_[at_ + i]) << (8U * i);
        }
        at_ += 4;
        return v;
    }
    std::uint8_t u8() { return has(1) ? bytes_[at_++] : std::uint8_t{0}; }
    std::string field() {
        const std::size_t size = u32();
        if (!has(size)) return {};
        std::string s;
        s.reserve(size);
        for (std::size_t i = 0; i < size; ++i) s += static_cast<char>(bytes_[at_ + i]);
        at_ += size;
        return s;
    }
    [[nodiscard]] bool has(std::size_t n) {
        if (bytes_.size() - at_ < n) ok_ = false;
        return ok_;
    }
    [[nodiscard]] bool ok() const { return ok_; }
    [[nodiscard]] std::size_t left() const { return bytes_.size() - at_; }

  private:
    std::span<const unsigned char> bytes_;
    std::size_t at_ = 0;
    bool ok_ = true;
};

}  // namespace

Result<FingerprintIndex> FingerprintIndex::build(std::vector<TrackInfo> tracks,
                                                 const std::function<Samples(std::size_t)>& audio,
                                                 unsigned threads) {
    std::vector<std::vector<Landmark>> landmarks(tracks.size());
    parallel_for(tracks.size(), threads, [&](std::size_t i) {
        ConstellationStream stream;
        std::vector<Peak> peaks;
        stream.push(audio(i), peaks);
        stream.finish(peaks);
        tracks[i].frames = stream.frames_seen();
        landmarks[i] = pair_peaks(peaks);
    });
    return build_from_landmarks(std::move(tracks), landmarks);
}

Result<FingerprintIndex> FingerprintIndex::build_from_landmarks(
    std::vector<TrackInfo> tracks, std::span<const std::vector<Landmark>> landmarks) {
    if (tracks.size() != landmarks.size()) return Error{"one landmark list is needed per track"};
    if (tracks.size() > Posting::kMaxTracks) return Error{"too many tracks for one index"};
    std::vector<std::uint64_t> entries;  // hash in the high half, posting in the low half
    for (std::size_t t = 0; t < tracks.size(); ++t) {
        if (tracks[t].frames > Posting::kMaxFrames) {
            return Error{tracks[t].isrc + " is longer than the 34 minutes an index entry can hold"};
        }
        for (const Landmark& mark : landmarks[t]) {
            const std::uint32_t hash = landmark_hash(mark);
            if (hash == kNoHash || mark.frame >= tracks[t].frames) continue;
            const Posting posting(static_cast<std::uint32_t>(t), mark.frame);
            entries.push_back((static_cast<std::uint64_t>(hash) << 32U) | posting.packed());
        }
    }
    std::ranges::sort(entries);
    entries.erase(std::unique(entries.begin(), entries.end()), entries.end());

    FingerprintIndex index;
    index.tracks_ = std::move(tracks);
    index.directory_.assign(kDirectorySize, 0);
    index.low_bits_.reserve(entries.size());
    index.postings_.reserve(entries.size());
    for (const std::uint64_t entry : entries) {
        const auto hash = static_cast<std::uint32_t>(entry >> 32U);
        ++index.directory_[(hash >> kLowBits) + 1];
        index.low_bits_.push_back(static_cast<std::uint8_t>(hash & 0xFFU));
        index.postings_.emplace_back(static_cast<std::uint32_t>(entry & 0xFFFFFFFFU));
    }
    for (std::size_t i = 1; i < kDirectorySize; ++i) index.directory_[i] += index.directory_[i - 1];
    return index;
}

std::span<const Posting> FingerprintIndex::find(std::uint32_t hash) const {
    if (hash >> kHashBits != 0) return {};
    const std::size_t bucket = hash >> kLowBits;
    const std::span<const std::uint8_t> low(low_bits_.data() + directory_[bucket],
                                            directory_[bucket + 1] - directory_[bucket]);
    const auto range = std::ranges::equal_range(low, static_cast<std::uint8_t>(hash & 0xFFU));
    const auto skip = static_cast<std::size_t>(range.begin() - low.begin());
    return std::span(postings_).subspan(directory_[bucket] + skip, range.size());
}

std::size_t FingerprintIndex::memory_bytes() const {
    return directory_.size() * sizeof(std::uint32_t) + low_bits_.size() +
           postings_.size() * sizeof(Posting);
}

std::vector<unsigned char> FingerprintIndex::serialise() const {
    Writer out;
    out.text(kMagic);
    out.u32(kVersion);
    out.u32(static_cast<std::uint32_t>(tracks_.size()));
    for (const TrackInfo& t : tracks_) {
        out.field(t.isrc);
        out.field(t.title);
        out.field(t.artist);
        out.u32(t.frames);
    }
    out.u32(static_cast<std::uint32_t>(postings_.size()));
    for (const std::uint32_t offset : directory_) out.u32(offset);
    out.bytes.insert(out.bytes.end(), low_bits_.begin(), low_bits_.end());
    for (const Posting p : postings_) out.u32(p.packed());
    out.u32(crc32(out.bytes.data(), out.bytes.size()));
    return std::move(out.bytes);
}

Result<FingerprintIndex> FingerprintIndex::deserialise(std::span<const unsigned char> bytes) {
    if (bytes.size() < kMagic.size() + 8 ||
        !std::equal(kMagic.begin(), kMagic.end(), bytes.begin(),
                    [](char c, unsigned char b) { return static_cast<unsigned char>(c) == b; })) {
        return Error{"not a fingerprint index"};
    }
    Reader tail(bytes.last(4));
    const std::span<const unsigned char> body = bytes.first(bytes.size() - 4);
    Reader in(body.subspan(kMagic.size()));
    if (const std::uint32_t version = in.u32(); version != kVersion) {
        return Error{"index version " + std::to_string(version) + " is not supported"};
    }
    if (tail.u32() != crc32(body.data(), body.size())) {
        return Error{"the index is damaged (checksum mismatch); rebuild it"};
    }
    FingerprintIndex index;
    const std::uint32_t tracks = in.u32();
    for (std::uint32_t t = 0; t < tracks && in.ok(); ++t) {
        TrackInfo info;
        info.isrc = in.field();
        info.title = in.field();
        info.artist = in.field();
        info.frames = in.u32();
        index.tracks_.push_back(std::move(info));
    }
    const std::size_t count = in.u32();
    if (!in.ok() || in.left() != kDirectorySize * 4 + count * 5) {
        return Error{"the index has an inconsistent size"};
    }
    index.directory_.reserve(kDirectorySize);
    for (std::size_t i = 0; i < kDirectorySize; ++i) index.directory_.push_back(in.u32());
    index.low_bits_.reserve(count);
    for (std::size_t i = 0; i < count; ++i) index.low_bits_.push_back(in.u8());
    index.postings_.reserve(count);
    for (std::size_t i = 0; i < count; ++i) index.postings_.emplace_back(in.u32());
    // A matching checksum proves the bytes are as written, not that the writer was correct.
    const bool sound = std::ranges::is_sorted(index.directory_) && index.directory_.front() == 0 &&
                       index.directory_.back() == count &&
                       std::ranges::all_of(index.postings_, [&index](Posting p) {
                           return p.track() < index.tracks_.size();
                       });
    if (!sound) return Error{"the index refers to postings or tracks that do not exist"};
    return index;
}

Result<std::size_t> FingerprintIndex::save(const std::filesystem::path& path) const {
    const auto bytes = serialise();
    const std::filesystem::path temporary = path.string() + ".tmp";
    {
        std::ofstream file(temporary, std::ios::binary | std::ios::trunc);
        std::copy(bytes.begin(), bytes.end(), std::ostreambuf_iterator<char>(file));
        file.flush();
        if (!file) return Error{"cannot write " + temporary.string()};
    }
    std::error_code failure;
    std::filesystem::rename(temporary, path, failure);
    if (failure) return Error{"cannot replace " + path.string() + ": " + failure.message()};
    return bytes.size();
}

Result<FingerprintIndex> FingerprintIndex::load(const std::filesystem::path& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) return Error{"cannot open " + path.string()};
    const std::vector<unsigned char> bytes{std::istreambuf_iterator<char>(file), {}};
    auto index = deserialise(bytes);
    if (!index) return Error{path.string() + ": " + index.error()};
    return index;
}

}  // namespace bmm
