#pragma once

/// Shard persistence: one file per shard, written atomically, with a header that
/// carries a CRC-32 of the payload so corruption is detected on read rather than
/// silently returned to the decoder.

#include <cstdint>
#include <filesystem>
#include <set>
#include <span>
#include <string>
#include <vector>

#include "vault/result.hpp"

namespace vault {

struct ShardKey {
    std::string object;
    std::uint32_t stripe{0};
    std::uint32_t index{0};

    [[nodiscard]] std::string filename() const;
    [[nodiscard]] bool operator<(const ShardKey& other) const;
};

/// 32-byte on-disk header. Little-endian fields, written field by field so the
/// layout does not depend on the compiler's struct padding.
struct ShardHeader {
    static constexpr std::uint32_t kMagic = 0x31485356;  // "VSH1"
    static constexpr std::size_t kSize = 32;

    std::uint32_t magic{kMagic};
    std::uint16_t version{1};
    std::uint16_t index{0};
    std::uint32_t stripe{0};
    std::uint32_t length{0};
    std::uint32_t payload_crc{0};
    std::uint32_t object_crc{0};  // CRC of the object name, a cheap misfile check
    std::uint32_t header_crc{0};
};

/// A directory tree of devices: `<root>/<device>/<object>/<stripe>-<index>.shard`.
/// Devices can be taken offline to simulate a failed disk; every read and write to
/// an offline device fails, as it would in a real rack.
class ShardStore {
  public:
    explicit ShardStore(std::filesystem::path root);

    [[nodiscard]] const std::filesystem::path& root() const noexcept { return root_; }

    [[nodiscard]] Status write(const std::string& device, const ShardKey& key,
                               std::span<const std::uint8_t> payload);
    [[nodiscard]] Result<std::vector<std::uint8_t>> read(const std::string& device,
                                                         const ShardKey& key) const;
    [[nodiscard]] Status remove(const std::string& device, const ShardKey& key);
    [[nodiscard]] bool exists(const std::string& device, const ShardKey& key) const;

    void take_offline(const std::string& device);
    void bring_online(const std::string& device);
    [[nodiscard]] bool online(const std::string& device) const;

    /// Flips one bit of a stored shard's payload, to prove the checksum catches it.
    [[nodiscard]] Status damage(const std::string& device, const ShardKey& key,
                                std::size_t byte_offset);

    [[nodiscard]] std::uintmax_t bytes_on_disk() const;

  private:
    [[nodiscard]] std::filesystem::path path_for(const std::string& device,
                                                 const ShardKey& key) const;

    std::filesystem::path root_;
    std::set<std::string> offline_;
};

}  // namespace vault
