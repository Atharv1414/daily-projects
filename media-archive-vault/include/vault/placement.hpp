#pragma once

/// Where each shard of a stripe goes.
///
/// Erasure coding only buys durability if the shards fail independently. Putting
/// seven of twelve shards in one rack means one power feed can destroy the object,
/// so placement caps how many shards share a failure domain and spreads the rest
/// over the least-loaded device in each rack.

#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "vault/result.hpp"

namespace vault {

struct Device {
    std::string id;
    std::string rack;
};

class Topology {
  public:
    Topology() = default;
    explicit Topology(std::vector<Device> devices);

    /// `racks` racks of `per_rack` devices, named r1/d1 ... for tests and demos.
    [[nodiscard]] static Topology grid(std::size_t racks, std::size_t per_rack);

    [[nodiscard]] const std::vector<Device>& devices() const noexcept { return devices_; }
    [[nodiscard]] std::vector<std::string> racks() const;
    [[nodiscard]] Result<std::string> rack_of(const std::string& device) const;
    [[nodiscard]] std::size_t size() const noexcept { return devices_.size(); }

  private:
    std::vector<Device> devices_;
};

struct PlacementPolicy {
    /// At most this many shards of one stripe in a single rack. With m parity
    /// shards, a cap of m means losing a whole rack is always survivable.
    std::size_t max_shards_per_rack{1};
};

/// Which device holds each shard index, plus how full each device now is.
struct Placement {
    std::vector<std::string> device_for_shard;
    std::map<std::string, std::size_t> shards_per_rack;
};

/// Chooses devices for `shard_count` shards. `load` carries the number of shards
/// already on each device, so successive objects spread rather than stack.
[[nodiscard]] Result<Placement> plan_placement(const Topology& topology, std::size_t shard_count,
                                               const PlacementPolicy& policy,
                                               std::map<std::string, std::size_t>& load,
                                               const std::vector<std::string>& avoid_devices = {});

/// Checks a placement against the policy; used after a repair moves shards about.
[[nodiscard]] Status check_placement(const Topology& topology,
                                     const std::vector<std::string>& device_for_shard,
                                     const PlacementPolicy& policy);

}  // namespace vault
