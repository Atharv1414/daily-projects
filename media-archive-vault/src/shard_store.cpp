#include "vault/shard_store.hpp"

#include <array>
#include <cstdio>
#include <fstream>
#include <system_error>
#include <tuple>
#include <utility>

#include "vault/crc32.hpp"

namespace vault {
namespace {

void put_u16(std::vector<std::uint8_t>& out, std::uint16_t value) {
    out.push_back(static_cast<std::uint8_t>(value & 0xFFU));
    out.push_back(static_cast<std::uint8_t>((value >> 8) & 0xFFU));
}

void put_u32(std::vector<std::uint8_t>& out, std::uint32_t value) {
    for (int shift = 0; shift < 32; shift += 8) {
        out.push_back(static_cast<std::uint8_t>((value >> shift) & 0xFFU));
    }
}

std::uint16_t get_u16(std::span<const std::uint8_t> bytes, std::size_t offset) {
    return static_cast<std::uint16_t>(bytes[offset] |
                                      (static_cast<std::uint16_t>(bytes[offset + 1]) << 8));
}

std::uint32_t get_u32(std::span<const std::uint8_t> bytes, std::size_t offset) {
    std::uint32_t value = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        value |= static_cast<std::uint32_t>(bytes[offset + i]) << (8 * i);
    }
    return value;
}

std::vector<std::uint8_t> serialise(const ShardHeader& header) {
    std::vector<std::uint8_t> out;
    out.reserve(ShardHeader::kSize);
    put_u32(out, header.magic);
    put_u16(out, header.version);
    put_u16(out, header.index);
    put_u32(out, header.stripe);
    put_u32(out, header.length);
    put_u32(out, header.payload_crc);
    put_u32(out, header.object_crc);
    const std::uint32_t header_crc = crc32(std::span<const std::uint8_t>(out));
    put_u32(out, header_crc);
    out.resize(ShardHeader::kSize, 0);
    return out;
}

Result<ShardHeader> parse(std::span<const std::uint8_t> bytes) {
    if (bytes.size() < ShardHeader::kSize) {
        return make_error(ErrorCode::kChecksumMismatch, "shard file is shorter than its header");
    }
    ShardHeader header;
    header.magic = get_u32(bytes, 0);
    header.version = get_u16(bytes, 4);
    header.index = get_u16(bytes, 6);
    header.stripe = get_u32(bytes, 8);
    header.length = get_u32(bytes, 12);
    header.payload_crc = get_u32(bytes, 16);
    header.object_crc = get_u32(bytes, 20);
    header.header_crc = get_u32(bytes, 24);
    if (header.magic != ShardHeader::kMagic) {
        return make_error(ErrorCode::kChecksumMismatch, "shard file has the wrong magic number");
    }
    const std::uint32_t expected = crc32(bytes.subspan(0, 24));
    if (expected != header.header_crc) {
        return make_error(ErrorCode::kChecksumMismatch, "shard header checksum does not match");
    }
    return header;
}

std::uint32_t name_crc(const std::string& name) {
    return crc32(std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(name.data()),
                                               name.size()));
}

}  // namespace

std::string ShardKey::filename() const {
    return std::to_string(stripe) + "-" + std::to_string(index) + ".shard";
}

bool ShardKey::operator<(const ShardKey& other) const {
    return std::tie(object, stripe, index) < std::tie(other.object, other.stripe, other.index);
}

ShardStore::ShardStore(std::filesystem::path root) : root_(std::move(root)) {
    std::error_code ec;
    std::filesystem::create_directories(root_, ec);
}

std::filesystem::path ShardStore::path_for(const std::string& device, const ShardKey& key) const {
    return root_ / device / key.object / key.filename();
}

void ShardStore::take_offline(const std::string& device) { offline_.insert(device); }
void ShardStore::bring_online(const std::string& device) { offline_.erase(device); }
bool ShardStore::online(const std::string& device) const { return !offline_.contains(device); }

Status ShardStore::write(const std::string& device, const ShardKey& key,
                         std::span<const std::uint8_t> payload) {
    if (!online(device)) {
        return make_error(ErrorCode::kIoFailure, "device " + device + " is offline");
    }
    if (payload.size() > 0xFFFFFFFFULL) {
        return make_error(ErrorCode::kInvalidArgument, "shard payload too large");
    }
    ShardHeader header;
    header.index = static_cast<std::uint16_t>(key.index);
    header.stripe = key.stripe;
    header.length = static_cast<std::uint32_t>(payload.size());
    header.payload_crc = crc32(payload);
    header.object_crc = name_crc(key.object);

    const std::filesystem::path final_path = path_for(device, key);
    std::error_code ec;
    std::filesystem::create_directories(final_path.parent_path(), ec);
    if (ec) {
        return make_error(
            ErrorCode::kIoFailure,
            "cannot create " + final_path.parent_path().string() + ": " + ec.message());
    }
    const std::filesystem::path temp_path = final_path.string() + ".tmp";
    {
        std::ofstream out(temp_path, std::ios::binary | std::ios::trunc);
        if (!out) {
            return make_error(ErrorCode::kIoFailure, "cannot open " + temp_path.string());
        }
        const auto head = serialise(header);
        out.write(reinterpret_cast<const char*>(head.data()),
                  static_cast<std::streamsize>(head.size()));
        out.write(reinterpret_cast<const char*>(payload.data()),
                  static_cast<std::streamsize>(payload.size()));
        out.flush();
        if (!out) {
            return make_error(ErrorCode::kIoFailure, "write failed for " + temp_path.string());
        }
    }
    // Rename over the old shard: a reader sees either the whole previous shard or
    // the whole new one, never a half-written file.
    std::filesystem::rename(temp_path, final_path, ec);
    if (ec) {
        std::filesystem::remove(temp_path, ec);
        return make_error(ErrorCode::kIoFailure, "rename failed: " + ec.message());
    }
    return Status{};
}

Result<std::vector<std::uint8_t>> ShardStore::read(const std::string& device,
                                                   const ShardKey& key) const {
    if (!online(device)) {
        return make_error(ErrorCode::kIoFailure, "device " + device + " is offline");
    }
    const std::filesystem::path path = path_for(device, key);
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        return make_error(ErrorCode::kNotFound, "no shard at " + path.string());
    }
    std::vector<std::uint8_t> raw{std::istreambuf_iterator<char>(in),
                                  std::istreambuf_iterator<char>()};
    auto header = parse(std::span<const std::uint8_t>(raw));
    if (!header) {
        return header.error();
    }
    if (raw.size() != ShardHeader::kSize + header.value().length) {
        return make_error(ErrorCode::kChecksumMismatch, "shard length does not match its header");
    }
    if (header.value().object_crc != name_crc(key.object) || header.value().stripe != key.stripe ||
        header.value().index != static_cast<std::uint16_t>(key.index)) {
        return make_error(ErrorCode::kChecksumMismatch, "shard belongs to a different stripe");
    }
    std::vector<std::uint8_t> payload(raw.begin() + static_cast<std::ptrdiff_t>(ShardHeader::kSize),
                                      raw.end());
    if (crc32(std::span<const std::uint8_t>(payload)) != header.value().payload_crc) {
        return make_error(ErrorCode::kChecksumMismatch,
                          "shard " + path.string() + " failed its payload checksum");
    }
    return payload;
}

Status ShardStore::remove(const std::string& device, const ShardKey& key) {
    std::error_code ec;
    const bool gone = std::filesystem::remove(path_for(device, key), ec);
    if (ec) {
        return make_error(ErrorCode::kIoFailure, ec.message());
    }
    if (!gone) {
        return make_error(ErrorCode::kNotFound, "nothing to remove");
    }
    return Status{};
}

bool ShardStore::exists(const std::string& device, const ShardKey& key) const {
    std::error_code ec;
    return std::filesystem::exists(path_for(device, key), ec);
}

Status ShardStore::damage(const std::string& device, const ShardKey& key, std::size_t byte_offset) {
    const std::filesystem::path path = path_for(device, key);
    std::fstream file(path, std::ios::binary | std::ios::in | std::ios::out);
    if (!file) {
        return make_error(ErrorCode::kNotFound, "no shard at " + path.string());
    }
    const auto offset = static_cast<std::streamoff>(ShardHeader::kSize + byte_offset);
    file.seekg(offset);
    char byte = 0;
    file.read(&byte, 1);
    if (!file) {
        return make_error(ErrorCode::kInvalidArgument, "offset past the end of the shard");
    }
    byte = static_cast<char>(static_cast<unsigned char>(byte) ^ 0x40U);
    file.seekp(offset);
    file.write(&byte, 1);
    file.flush();
    if (!file) {
        return make_error(ErrorCode::kIoFailure, "could not rewrite the damaged byte");
    }
    return Status{};
}

std::uintmax_t ShardStore::bytes_on_disk() const {
    std::uintmax_t total = 0;
    std::error_code ec;
    for (const auto& entry : std::filesystem::recursive_directory_iterator(root_, ec)) {
        if (entry.is_regular_file(ec)) {
            total += entry.file_size(ec);
        }
    }
    return total;
}

}  // namespace vault
