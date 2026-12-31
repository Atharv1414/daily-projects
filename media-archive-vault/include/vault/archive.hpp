#pragma once

/// The object layer: splitting a programme into stripes, encoding them, placing the
/// shards, reading them back through failures, and scrubbing for bit rot.

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <map>
#include <optional>
#include <span>
#include <string>
#include <vector>

#include "vault/codec.hpp"
#include "vault/placement.hpp"
#include "vault/result.hpp"
#include "vault/shard_store.hpp"

namespace vault {

struct ArchiveConfig {
    std::size_t k{8};
    std::size_t m{4};
    std::size_t shard_size{1U << 20};  // 1 MiB: one stripe is k * shard_size of video
    std::size_t max_shards_per_rack{1};
    std::size_t threads{0};  // 0 means "as many as the machine has"
};

/// What the archive knows about one object. Written next to the shards so a cold
/// start needs nothing but the directory tree.
struct Manifest {
    std::string object;
    std::uint64_t size{0};
    std::size_t k{0};
    std::size_t m{0};
    std::size_t shard_size{0};
    std::size_t stripes{0};
    std::uint32_t object_crc{0};
    /// device_for_shard[stripe][index]
    std::vector<std::vector<std::string>> devices;

    [[nodiscard]] std::string to_text() const;
    [[nodiscard]] static Result<Manifest> parse(const std::string& text);
};

struct PutReport {
    std::string object;
    std::uint64_t logical_bytes{0};
    std::uint64_t stored_bytes{0};
    std::size_t stripes{0};
    std::size_t shards{0};
    [[nodiscard]] double overhead() const;
};

struct ScrubReport {
    std::size_t shards_checked{0};
    std::size_t checksum_failures{0};
    std::size_t unreadable{0};
    std::size_t parity_mismatches{0};
    std::size_t shards_repaired{0};
    std::size_t stripes_at_risk{0};  // fewer than m spare shards left
    bool data_loss{false};

    [[nodiscard]] std::size_t damaged() const { return checksum_failures + unreadable; }
};

class Archive {
  public:
    [[nodiscard]] static Result<Archive> open(std::filesystem::path root, Topology topology,
                                              ArchiveConfig config);

    [[nodiscard]] const ArchiveConfig& config() const noexcept { return config_; }
    [[nodiscard]] ShardStore& store() noexcept { return store_; }
    [[nodiscard]] const Topology& topology() const noexcept { return topology_; }

    /// Stores an object. Overwriting an existing name is refused: an archive is
    /// append-only, so a reader can never race a rewrite.
    [[nodiscard]] Result<PutReport> put(const std::string& name,
                                        std::span<const std::uint8_t> data);

    /// Reads an object back, reconstructing any stripe that is short of shards.
    [[nodiscard]] Result<std::vector<std::uint8_t>> get(const std::string& name) const;

    /// How many shards of an object had to be reconstructed on the last read.
    [[nodiscard]] std::size_t last_read_reconstructions() const noexcept {
        return last_reconstructions_;
    }

    [[nodiscard]] Result<Manifest> manifest(const std::string& name) const;
    [[nodiscard]] std::vector<std::string> objects() const;

    /// Checks every shard of an object and rebuilds the bad ones in place.
    [[nodiscard]] Result<ScrubReport> scrub(const std::string& name);
    [[nodiscard]] Result<ScrubReport> scrub_all();

    /// Marks a device as lost and rebuilds everything that lived on it onto other
    /// devices, respecting the rack cap. Returns the number of shards moved.
    [[nodiscard]] Result<std::size_t> evacuate_device(const std::string& device);

    [[nodiscard]] std::uintmax_t bytes_on_disk() const { return store_.bytes_on_disk(); }

  private:
    Archive(std::filesystem::path root, Topology topology, ArchiveConfig config, ReedSolomon codec);

    [[nodiscard]] static Status validate_name(const std::string& name);
    [[nodiscard]] std::filesystem::path manifest_path(const std::string& name) const;
    [[nodiscard]] Status write_manifest(const Manifest& manifest) const;
    [[nodiscard]] Result<Stripe> load_stripe(const Manifest& manifest, std::size_t stripe,
                                             std::vector<bool>& readable) const;
    [[nodiscard]] std::size_t stripe_length(const Manifest& manifest, std::size_t stripe) const;

    std::filesystem::path root_;
    Topology topology_;
    ArchiveConfig config_;
    ReedSolomon codec_;
    ShardStore store_;
    std::map<std::string, std::size_t> load_;
    mutable std::size_t last_reconstructions_{0};
};

}  // namespace vault
