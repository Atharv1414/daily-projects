#include "rt/snapshot.hpp"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>

namespace rt {
namespace {

constexpr std::array<char, 8> kMagic{'R', 'T', 'I', 'M', 'E', 'A', 'R', 'C'};
constexpr std::uint32_t kVersion = 1;
/// A race archive is large but not unbounded. These caps turn a corrupted length into a refusal
/// rather than an allocation of whatever the damaged bytes happened to say.
constexpr std::uint32_t kMaxStringBytes = 1u << 16U;
constexpr std::uint64_t kMaxItems = 50'000'000;

class Writer {
  public:
    void u8(std::uint8_t value) { bytes_.push_back(static_cast<std::byte>(value)); }

    void u32(std::uint32_t value) {
        for (unsigned shift = 0; shift < 32U; shift += 8U) {
            u8(static_cast<std::uint8_t>((value >> shift) & 0xFFU));
        }
    }

    void u64(std::uint64_t value) {
        for (unsigned shift = 0; shift < 64U; shift += 8U) {
            u8(static_cast<std::uint8_t>((value >> shift) & 0xFFU));
        }
    }

    void i64(std::int64_t value) { u64(static_cast<std::uint64_t>(value)); }
    void f64(double value) {
        std::uint64_t bits = 0;
        std::memcpy(&bits, &value, sizeof(bits));
        u64(bits);
    }

    void text(const std::string& value) {
        if (value.size() > kMaxStringBytes) {
            throw std::length_error("string too long for the archive format");
        }
        u32(static_cast<std::uint32_t>(value.size()));
        for (const char character : value) {
            u8(static_cast<std::uint8_t>(character));
        }
    }

    [[nodiscard]] const std::vector<std::byte>& bytes() const noexcept { return bytes_; }

  private:
    std::vector<std::byte> bytes_;
};

/// Every read is bounds-checked against what is left of the buffer, so a truncated or tampered
/// file fails cleanly instead of reading past the end.
class Reader {
  public:
    explicit Reader(std::span<const std::byte> bytes) : bytes_(bytes) {}

    std::uint8_t u8() {
        if (position_ >= bytes_.size()) {
            throw std::out_of_range("archive ends mid-record");
        }
        return static_cast<std::uint8_t>(bytes_[position_++]);
    }

    std::uint32_t u32() {
        std::uint32_t value = 0;
        for (unsigned shift = 0; shift < 32U; shift += 8U) {
            value |= static_cast<std::uint32_t>(u8()) << shift;
        }
        return value;
    }

    std::uint64_t u64() {
        std::uint64_t value = 0;
        for (unsigned shift = 0; shift < 64U; shift += 8U) {
            value |= static_cast<std::uint64_t>(u8()) << shift;
        }
        return value;
    }

    std::int64_t i64() { return static_cast<std::int64_t>(u64()); }

    double f64() {
        const std::uint64_t bits = u64();
        double value = 0.0;
        std::memcpy(&value, &bits, sizeof(value));
        return value;
    }

    std::string text() {
        const std::uint32_t length = u32();
        if (length > kMaxStringBytes || length > bytes_.size() - position_) {
            throw std::out_of_range("archive claims a string longer than the file");
        }
        std::string value(length, '\0');
        for (std::uint32_t index = 0; index < length; ++index) {
            value[index] = static_cast<char>(u8());
        }
        return value;
    }

    /// A count of items, each at least `bytes_each` long: refuses counts the file cannot hold.
    std::uint64_t count(std::uint64_t bytes_each) {
        const std::uint64_t value = u64();
        const std::uint64_t left = bytes_.size() - position_;
        if (value > kMaxItems || (bytes_each > 0 && value > left / bytes_each)) {
            throw std::out_of_range("archive claims more records than the file holds");
        }
        return value;
    }

    [[nodiscard]] std::size_t position() const noexcept { return position_; }
    [[nodiscard]] std::size_t remaining() const noexcept { return bytes_.size() - position_; }

  private:
    std::span<const std::byte> bytes_;
    std::size_t position_ = 0;
};

std::array<std::uint32_t, 256> make_crc_table() {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t index = 0; index < 256; ++index) {
        std::uint32_t value = index;
        for (int bit = 0; bit < 8; ++bit) {
            value = ((value & 1U) != 0U) ? (0xEDB88320U ^ (value >> 1U)) : (value >> 1U);
        }
        table[index] = value;
    }
    return table;
}

}  // namespace

std::uint32_t crc32(std::span<const std::byte> bytes, std::uint32_t seed) {
    static const std::array<std::uint32_t, 256> table = make_crc_table();
    std::uint32_t value = ~seed;
    for (const std::byte byte : bytes) {
        value = table[(value ^ static_cast<std::uint32_t>(byte)) & 0xFFU] ^ (value >> 8U);
    }
    return ~value;
}

void save_archive(const std::filesystem::path& path, const RaceArchive& archive) {
    Writer writer;
    writer.u32(kVersion);
    writer.text(archive.course.name);
    writer.i64(archive.course.gun_time);
    writer.i64(archive.course.cut_off);
    writer.f64(archive.course.fastest_metres_per_second);
    writer.u64(archive.course.mats.size());
    for (const Mat& mat : archive.course.mats) {
        writer.u32(mat.id);
        writer.text(mat.name);
        writer.f64(mat.metres);
        writer.u8(mat.mandatory ? 1U : 0U);
        writer.i64(mat.reread_window);
    }

    writer.u64(archive.entrants.size());
    for (const Entrant& entrant : archive.entrants) {
        writer.u32(entrant.tag);
        writer.u32(entrant.bib);
        writer.text(entrant.name);
        writer.text(entrant.club);
        writer.text(entrant.category);
        writer.u8(static_cast<std::uint8_t>(entrant.division));
        writer.u32(entrant.team);
        writer.u8(entrant.leg);
        writer.u8(entrant.elite ? 1U : 0U);
    }

    writer.u64(archive.reads.size());
    for (const TagRead& read : archive.reads) {
        writer.u32(read.tag);
        writer.u32(read.mat);
        writer.u8(read.antenna);
        writer.u32(static_cast<std::uint32_t>(read.rssi_dbm + 200));
        writer.i64(read.device_time);
    }

    writer.u64(archive.syncs.size());
    for (const auto& [mat, samples] : archive.syncs) {
        writer.u32(mat);
        writer.u64(samples.size());
        for (const SyncSample& sample : samples) {
            writer.i64(sample.true_time);
            writer.i64(sample.device_time);
        }
    }

    const std::vector<std::byte>& payload = writer.bytes();
    const std::uint32_t checksum = crc32(payload);

    // Write beside the target and rename: a power cut in a timing truck then leaves either the
    // old archive or the new one, never a half of each.
    std::filesystem::path temporary = path;
    temporary += ".part";
    {
        std::ofstream out(temporary, std::ios::binary | std::ios::trunc);
        if (!out) {
            throw std::runtime_error("cannot write " + temporary.string());
        }
        out.write(kMagic.data(), static_cast<std::streamsize>(kMagic.size()));
        out.write(reinterpret_cast<const char*>(payload.data()),
                  static_cast<std::streamsize>(payload.size()));
        std::array<char, 4> tail{};
        for (unsigned index = 0; index < 4U; ++index) {
            tail[index] = static_cast<char>((checksum >> (index * 8U)) & 0xFFU);
        }
        out.write(tail.data(), static_cast<std::streamsize>(tail.size()));
        out.flush();
        if (!out) {
            throw std::runtime_error("cannot write " + temporary.string());
        }
    }
    std::filesystem::rename(temporary, path);
}

std::optional<RaceArchive> load_archive(const std::filesystem::path& path, std::string* error) {
    const auto fail = [&](const std::string& message) -> std::optional<RaceArchive> {
        if (error != nullptr) {
            *error = message;
        }
        return std::nullopt;
    };

    std::ifstream in(path, std::ios::binary);
    if (!in) {
        return fail("cannot open " + path.string());
    }
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (raw.size() < kMagic.size() + 4) {
        return fail("file is too short to be an archive");
    }
    if (!std::equal(kMagic.begin(), kMagic.end(), raw.begin())) {
        return fail("not a race archive");
    }

    const std::size_t payload_size = raw.size() - kMagic.size() - 4;
    const auto* bytes = reinterpret_cast<const std::byte*>(raw.data());
    const std::span<const std::byte> payload(bytes + kMagic.size(), payload_size);
    std::uint32_t stored = 0;
    for (unsigned index = 0; index < 4U; ++index) {
        stored |=
            static_cast<std::uint32_t>(static_cast<unsigned char>(raw[raw.size() - 4 + index]))
            << (index * 8U);
    }
    if (crc32(payload) != stored) {
        return fail("checksum does not match: the archive is damaged");
    }

    try {
        Reader reader(payload);
        if (reader.u32() != kVersion) {
            return fail("archive was written by a different version of the engine");
        }
        RaceArchive archive;
        archive.course.name = reader.text();
        archive.course.gun_time = reader.i64();
        archive.course.cut_off = reader.i64();
        archive.course.fastest_metres_per_second = reader.f64();
        const std::uint64_t mats = reader.count(21);
        for (std::uint64_t index = 0; index < mats; ++index) {
            Mat mat;
            mat.id = static_cast<MatId>(reader.u32());
            mat.name = reader.text();
            mat.metres = reader.f64();
            mat.mandatory = reader.u8() != 0U;
            mat.reread_window = reader.i64();
            archive.course.mats.push_back(mat);
        }

        const std::uint64_t entrants = reader.count(26);
        archive.entrants.reserve(static_cast<std::size_t>(entrants));
        for (std::uint64_t index = 0; index < entrants; ++index) {
            Entrant entrant;
            entrant.tag = reader.u32();
            entrant.bib = reader.u32();
            entrant.name = reader.text();
            entrant.club = reader.text();
            entrant.category = reader.text();
            entrant.division = static_cast<Division>(reader.u8());
            entrant.team = reader.u32();
            entrant.leg = reader.u8();
            entrant.elite = reader.u8() != 0U;
            archive.entrants.push_back(std::move(entrant));
        }

        const std::uint64_t reads = reader.count(21);
        archive.reads.reserve(static_cast<std::size_t>(reads));
        for (std::uint64_t index = 0; index < reads; ++index) {
            TagRead read;
            read.tag = reader.u32();
            read.mat = static_cast<MatId>(reader.u32());
            read.antenna = reader.u8();
            read.rssi_dbm =
                static_cast<std::int16_t>(static_cast<std::int32_t>(reader.u32()) - 200);
            read.device_time = reader.i64();
            archive.reads.push_back(read);
        }

        const std::uint64_t sync_mats = reader.count(12);
        for (std::uint64_t index = 0; index < sync_mats; ++index) {
            const auto mat = static_cast<MatId>(reader.u32());
            const std::uint64_t samples = reader.count(16);
            std::vector<SyncSample> list;
            list.reserve(static_cast<std::size_t>(samples));
            for (std::uint64_t sample = 0; sample < samples; ++sample) {
                SyncSample entry;
                entry.true_time = reader.i64();
                entry.device_time = reader.i64();
                list.push_back(entry);
            }
            archive.syncs.emplace(mat, std::move(list));
        }

        if (reader.remaining() != 0) {
            return fail("archive has trailing bytes");
        }
        if (archive.course.mats.empty()) {
            return fail("archive has no mats");
        }
        return archive;
    } catch (const std::exception& problem) {
        return fail(problem.what());
    }
}

}  // namespace rt
