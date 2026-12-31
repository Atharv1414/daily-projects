#include "vault/placement.hpp"

#include <algorithm>
#include <set>
#include <utility>

namespace vault {

Topology::Topology(std::vector<Device> devices) : devices_(std::move(devices)) {}

Topology Topology::grid(std::size_t racks, std::size_t per_rack) {
    std::vector<Device> devices;
    devices.reserve(racks * per_rack);
    for (std::size_t r = 1; r <= racks; ++r) {
        for (std::size_t d = 1; d <= per_rack; ++d) {
            devices.push_back(
                Device{"r" + std::to_string(r) + "d" + std::to_string(d), "r" + std::to_string(r)});
        }
    }
    return Topology(std::move(devices));
}

std::vector<std::string> Topology::racks() const {
    std::set<std::string> unique;
    for (const auto& device : devices_) {
        unique.insert(device.rack);
    }
    return {unique.begin(), unique.end()};
}

Result<std::string> Topology::rack_of(const std::string& device) const {
    for (const auto& candidate : devices_) {
        if (candidate.id == device) {
            return candidate.rack;
        }
    }
    return make_error(ErrorCode::kNotFound, "no device named " + device);
}

Result<Placement> plan_placement(const Topology& topology, std::size_t shard_count,
                                 const PlacementPolicy& policy,
                                 std::map<std::string, std::size_t>& load,
                                 const std::vector<std::string>& avoid_devices) {
    if (shard_count == 0) {
        return make_error(ErrorCode::kInvalidArgument, "a stripe needs at least one shard");
    }
    if (policy.max_shards_per_rack == 0) {
        return make_error(ErrorCode::kInvalidArgument, "max_shards_per_rack must be positive");
    }
    const std::set<std::string> avoid(avoid_devices.begin(), avoid_devices.end());

    // Usable devices, grouped by rack, excluding anything the caller rules out.
    std::map<std::string, std::vector<const Device*>> by_rack;
    for (const auto& device : topology.devices()) {
        if (!avoid.contains(device.id)) {
            by_rack[device.rack].push_back(&device);
        }
    }

    std::size_t capacity = 0;
    for (const auto& [rack, devices] : by_rack) {
        capacity += std::min(policy.max_shards_per_rack, devices.size());
    }
    if (capacity < shard_count) {
        return make_error(ErrorCode::kPlacementImpossible,
                          "topology holds at most " + std::to_string(capacity) + " of the " +
                              std::to_string(shard_count) + " shards within the rack cap");
    }

    Placement placement;
    placement.device_for_shard.reserve(shard_count);
    std::map<std::string, std::size_t> used_in_rack;
    std::set<std::string> used_devices;

    for (std::size_t shard = 0; shard < shard_count; ++shard) {
        const Device* best = nullptr;
        std::size_t best_rack_use = 0;
        for (const auto& [rack, devices] : by_rack) {
            const std::size_t rack_use = used_in_rack[rack];
            if (rack_use >= policy.max_shards_per_rack) {
                continue;
            }
            for (const Device* device : devices) {
                if (used_devices.contains(device->id)) {
                    continue;  // never two shards of one stripe on one disk
                }
                const std::size_t device_load = load[device->id];
                if (best == nullptr || rack_use < best_rack_use ||
                    (rack_use == best_rack_use &&
                     std::pair(device_load, device->id) < std::pair(load[best->id], best->id))) {
                    best = device;
                    best_rack_use = rack_use;
                }
            }
        }
        if (best == nullptr) {
            return make_error(ErrorCode::kPlacementImpossible,
                              "ran out of devices at shard " + std::to_string(shard));
        }
        placement.device_for_shard.push_back(best->id);
        placement.shards_per_rack[best->rack] += 1;
        used_in_rack[best->rack] += 1;
        used_devices.insert(best->id);
        load[best->id] += 1;
    }
    return placement;
}

Status check_placement(const Topology& topology, const std::vector<std::string>& device_for_shard,
                       const PlacementPolicy& policy) {
    std::map<std::string, std::size_t> per_rack;
    std::set<std::string> seen;
    for (const auto& device : device_for_shard) {
        auto rack = topology.rack_of(device);
        if (!rack) {
            return rack.error();
        }
        if (!seen.insert(device).second) {
            return make_error(ErrorCode::kPlacementImpossible,
                              "device " + device + " holds two shards of one stripe");
        }
        per_rack[rack.value()] += 1;
    }
    for (const auto& [rack, count] : per_rack) {
        if (count > policy.max_shards_per_rack) {
            return make_error(ErrorCode::kPlacementImpossible,
                              "rack " + rack + " holds " + std::to_string(count) +
                                  " shards, the cap is " +
                                  std::to_string(policy.max_shards_per_rack));
        }
    }
    return Status{};
}

}  // namespace vault
