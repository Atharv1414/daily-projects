#include "vault/archive.hpp"

#include <algorithm>
#include <fstream>
#include <iterator>
#include <mutex>
#include <sstream>
#include <system_error>
#include <utility>

#include "vault/crc32.hpp"
#include "vault/parallel.hpp"

namespace vault {
namespace {

constexpr const char* kManifestDir = "manifests";

std::uint32_t crc_of(const std::vector<std::uint8_t>& bytes) {
    return crc32(std::span<const std::uint8_t>(bytes));
}

}  // namespace

double PutReport::overhead() const {
    return logical_bytes == 0
               ? 0.0
               : static_cast<double>(stored_bytes) / static_cast<double>(logical_bytes);
}

std::string Manifest::to_text() const {
    std::ostringstream out;
    out << "vault-manifest 1\n";
    out << "object " << object << '\n';
    out << "size " << size << '\n';
    out << "scheme " << k << ' ' << m << ' ' << shard_size << '\n';
    out << "stripes " << stripes << '\n';
    out << "crc " << object_crc << '\n';
    for (std::size_t s = 0; s < devices.size(); ++s) {
        for (std::size_t i = 0; i < devices[s].size(); ++i) {
            out << "shard " << s << ' ' << i << ' ' << devices[s][i] << '\n';
        }
    }
    return out.str();
}

Result<Manifest> Manifest::parse(const std::string& text) {
    Manifest manifest;
    std::istringstream in(text);
    std::string line;
    bool header_seen = false;
    while (std::getline(in, line)) {
        if (line.empty()) {
            continue;
        }
        std::istringstream fields(line);
        std::string keyword;
        fields >> keyword;
        if (keyword == "vault-manifest") {
            int version = 0;
            fields >> version;
            if (version != 1) {
                return make_error(
                    ErrorCode::kCorruptManifest,
                    "manifest version " + std::to_string(version) + " is not supported");
            }
            header_seen = true;
        } else if (keyword == "object") {
            fields >> manifest.object;
        } else if (keyword == "size") {
            fields >> manifest.size;
        } else if (keyword == "scheme") {
            fields >> manifest.k >> manifest.m >> manifest.shard_size;
        } else if (keyword == "stripes") {
            fields >> manifest.stripes;
            manifest.devices.assign(manifest.stripes, {});
        } else if (keyword == "crc") {
            fields >> manifest.object_crc;
        } else if (keyword == "shard") {
            std::size_t stripe = 0;
            std::size_t index = 0;
            std::string device;
            fields >> stripe >> index >> device;
            if (stripe >= manifest.devices.size()) {
                return make_error(ErrorCode::kCorruptManifest, "shard line names stripe " +
                                                                   std::to_string(stripe) +
                                                                   " outside the declared count");
            }
            auto& row = manifest.devices[stripe];
            if (row.size() <= index) {
                row.resize(index + 1);
            }
            row[index] = device;
        } else {
            return make_error(ErrorCode::kCorruptManifest, "unknown keyword '" + keyword + "'");
        }
        if (fields.fail()) {
            return make_error(ErrorCode::kCorruptManifest, "malformed line: " + line);
        }
    }
    if (!header_seen || manifest.object.empty() || manifest.k == 0 || manifest.shard_size == 0) {
        return make_error(ErrorCode::kCorruptManifest, "manifest is missing required fields");
    }
    const std::size_t n = manifest.k + manifest.m;
    for (const auto& row : manifest.devices) {
        if (row.size() != n) {
            return make_error(ErrorCode::kCorruptManifest, "a stripe lists " +
                                                               std::to_string(row.size()) + " of " +
                                                               std::to_string(n) + " shards");
        }
        for (const auto& device : row) {
            if (device.empty()) {
                return make_error(ErrorCode::kCorruptManifest, "a shard has no device");
            }
        }
    }
    return manifest;
}

Archive::Archive(std::filesystem::path root, Topology topology, ArchiveConfig config,
                 ReedSolomon codec)
    : root_(std::move(root)),
      topology_(std::move(topology)),
      config_(config),
      codec_(std::move(codec)),
      store_(root_ / "shards") {
    std::error_code ec;
    std::filesystem::create_directories(root_ / kManifestDir, ec);
}

Result<Archive> Archive::open(std::filesystem::path root, Topology topology, ArchiveConfig config) {
    if (config.shard_size == 0) {
        return make_error(ErrorCode::kInvalidArgument, "shard size must be positive");
    }
    if (topology.size() == 0) {
        return make_error(ErrorCode::kInvalidArgument, "a topology needs at least one device");
    }
    auto codec = ReedSolomon::create(config.k, config.m);
    if (!codec) {
        return codec.error();
    }
    const std::size_t n = config.k + config.m;
    if (topology.racks().size() * config.max_shards_per_rack < n) {
        return make_error(ErrorCode::kPlacementImpossible,
                          "a " + std::to_string(config.k) + "+" + std::to_string(config.m) +
                              " stripe needs " + std::to_string(n) + " failure domains, the " +
                              "topology offers " +
                              std::to_string(topology.racks().size() * config.max_shards_per_rack));
    }
    return Archive(std::move(root), std::move(topology), config, std::move(codec).take());
}

Status Archive::validate_name(const std::string& name) {
    if (name.empty() || name.size() > 128) {
        return make_error(ErrorCode::kInvalidArgument, "object names are 1 to 128 characters");
    }
    for (const char c : name) {
        const bool allowed = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                             (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
        if (!allowed) {
            return make_error(ErrorCode::kInvalidArgument,
                              "object names may hold letters, digits, dot, dash and underscore");
        }
    }
    if (name.front() == '.') {
        return make_error(ErrorCode::kInvalidArgument, "object names may not start with a dot");
    }
    return Status{};
}

std::filesystem::path Archive::manifest_path(const std::string& name) const {
    return root_ / kManifestDir / (name + ".manifest");
}

Status Archive::write_manifest(const Manifest& manifest) const {
    const auto path = manifest_path(manifest.object);
    const auto temp = std::filesystem::path(path.string() + ".tmp");
    {
        std::ofstream out(temp, std::ios::trunc);
        if (!out) {
            return make_error(ErrorCode::kIoFailure, "cannot write " + temp.string());
        }
        out << manifest.to_text();
        out.flush();
        if (!out) {
            return make_error(ErrorCode::kIoFailure, "manifest write failed");
        }
    }
    std::error_code ec;
    std::filesystem::rename(temp, path, ec);
    if (ec) {
        return make_error(ErrorCode::kIoFailure, "manifest rename failed: " + ec.message());
    }
    return Status{};
}

Result<Manifest> Archive::manifest(const std::string& name) const {
    if (auto valid = validate_name(name); !valid) {
        return valid.error();
    }
    std::ifstream in(manifest_path(name));
    if (!in) {
        return make_error(ErrorCode::kNotFound, "no object named " + name);
    }
    const std::string text{std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
    return Manifest::parse(text);
}

std::vector<std::string> Archive::objects() const {
    std::vector<std::string> names;
    std::error_code ec;
    for (const auto& entry : std::filesystem::directory_iterator(root_ / kManifestDir, ec)) {
        const auto path = entry.path();
        if (path.extension() == ".manifest") {
            names.push_back(path.stem().string());
        }
    }
    std::sort(names.begin(), names.end());
    return names;
}

std::size_t Archive::stripe_length(const Manifest& manifest, std::size_t stripe) const {
    const std::size_t per_stripe = manifest.k * manifest.shard_size;
    const std::uint64_t offset = static_cast<std::uint64_t>(stripe) * per_stripe;
    if (offset >= manifest.size) {
        return 0;
    }
    return static_cast<std::size_t>(std::min<std::uint64_t>(per_stripe, manifest.size - offset));
}

Result<PutReport> Archive::put(const std::string& name, std::span<const std::uint8_t> data) {
    if (auto valid = validate_name(name); !valid) {
        return valid.error();
    }
    if (data.empty()) {
        return make_error(ErrorCode::kInvalidArgument, "refusing to store an empty object");
    }
    std::error_code ec;
    if (std::filesystem::exists(manifest_path(name), ec)) {
        return make_error(ErrorCode::kInvalidArgument,
                          "object " + name + " already exists; the archive is append-only");
    }

    const std::size_t per_stripe = config_.k * config_.shard_size;
    const std::size_t stripes = (data.size() + per_stripe - 1) / per_stripe;

    Manifest manifest;
    manifest.object = name;
    manifest.size = data.size();
    manifest.k = config_.k;
    manifest.m = config_.m;
    manifest.shard_size = config_.shard_size;
    manifest.stripes = stripes;
    manifest.object_crc = crc32(data);
    manifest.devices.resize(stripes);

    const PlacementPolicy policy{config_.max_shards_per_rack};
    for (std::size_t s = 0; s < stripes; ++s) {
        auto placement = plan_placement(topology_, codec_.n(), policy, load_);
        if (!placement) {
            return placement.error();
        }
        manifest.devices[s] = std::move(placement).take().device_for_shard;
    }

    // Encode every stripe, then write its shards. Stripes are independent, so the
    // work is handed out one stripe at a time to a pool of jthreads.
    std::mutex failure_mutex;
    std::optional<Error> failure;
    parallel_for(stripes, config_.threads, [&](std::size_t s) {
        const std::size_t offset = s * per_stripe;
        const std::size_t length = std::min(per_stripe, data.size() - offset);
        auto stripe = codec_.split(data.subspan(offset, length), config_.shard_size);
        if (!stripe) {
            const std::lock_guard<std::mutex> guard(failure_mutex);
            if (!failure) {
                failure = stripe.error();
            }
            return;
        }
        Stripe shards = std::move(stripe).take();
        if (auto status = codec_.encode(shards); !status) {
            const std::lock_guard<std::mutex> guard(failure_mutex);
            if (!failure) {
                failure = status.error();
            }
            return;
        }
        for (std::size_t i = 0; i < codec_.n(); ++i) {
            const ShardKey key{name, static_cast<std::uint32_t>(s), static_cast<std::uint32_t>(i)};
            // Each shard is its own file, so the writes need no lock; only the
            // first failure is recorded, and it stops the rest of this stripe.
            auto status = store_.write(manifest.devices[s][i], key,
                                       std::span<const std::uint8_t>(shards.shards[i]));
            if (!status) {
                const std::lock_guard<std::mutex> guard(failure_mutex);
                if (!failure) {
                    failure = status.error();
                }
                return;
            }
        }
    });
    if (failure) {
        return *failure;
    }
    if (auto status = write_manifest(manifest); !status) {
        return status.error();
    }

    PutReport report;
    report.object = name;
    report.logical_bytes = data.size();
    report.stripes = stripes;
    report.shards = stripes * codec_.n();
    report.stored_bytes = static_cast<std::uint64_t>(stripes) * codec_.n() * config_.shard_size;
    return report;
}

Result<Stripe> Archive::load_stripe(const Manifest& manifest, std::size_t stripe,
                                    std::vector<bool>& readable) const {
    Stripe shards = codec_.make_stripe(manifest.shard_size);
    readable.assign(codec_.n(), false);
    for (std::size_t i = 0; i < codec_.n(); ++i) {
        const ShardKey key{manifest.object, static_cast<std::uint32_t>(stripe),
                           static_cast<std::uint32_t>(i)};
        auto payload = store_.read(manifest.devices[stripe][i], key);
        if (!payload) {
            continue;  // missing, offline or corrupt: treated alike, as an erasure
        }
        if (payload.value().size() != manifest.shard_size) {
            continue;
        }
        shards.shards[i] = std::move(payload).take();
        shards.present[i] = true;
        readable[i] = true;
    }
    return shards;
}

Result<std::vector<std::uint8_t>> Archive::get(const std::string& name) const {
    auto manifest = this->manifest(name);
    if (!manifest) {
        return manifest.error();
    }
    const Manifest& meta = manifest.value();
    if (meta.k != config_.k || meta.m != config_.m) {
        return make_error(ErrorCode::kInvalidArgument,
                          "object " + name + " was written with a different scheme");
    }
    std::vector<std::uint8_t> out;
    out.reserve(static_cast<std::size_t>(meta.size));
    last_reconstructions_ = 0;

    for (std::size_t s = 0; s < meta.stripes; ++s) {
        std::vector<bool> readable;
        auto stripe = load_stripe(meta, s, readable);
        if (!stripe) {
            return stripe.error();
        }
        Stripe shards = std::move(stripe).take();
        const std::size_t have = shards.count_present();
        if (have < codec_.k()) {
            return make_error(ErrorCode::kTooManyMissing,
                              "stripe " + std::to_string(s) + " of " + name + " has only " +
                                  std::to_string(have) + " readable shards");
        }
        if (have < codec_.n()) {
            last_reconstructions_ += codec_.n() - have;
            if (auto status = codec_.reconstruct(shards); !status) {
                return status.error();
            }
        }
        auto piece = codec_.join(shards, stripe_length(meta, s));
        if (!piece) {
            return piece.error();
        }
        const auto& bytes = piece.value();
        out.insert(out.end(), bytes.begin(), bytes.end());
    }
    if (out.size() != meta.size) {
        return make_error(ErrorCode::kCorruptManifest, "rebuilt object has the wrong length");
    }
    if (crc_of(out) != meta.object_crc) {
        return make_error(ErrorCode::kChecksumMismatch,
                          "rebuilt object " + name + " fails its end-to-end checksum");
    }
    return out;
}

Result<ScrubReport> Archive::scrub(const std::string& name) {
    auto loaded = manifest(name);
    if (!loaded) {
        return loaded.error();
    }
    Manifest meta = std::move(loaded).take();
    ScrubReport report;
    bool manifest_changed = false;
    const PlacementPolicy policy{config_.max_shards_per_rack};

    for (std::size_t s = 0; s < meta.stripes; ++s) {
        std::vector<bool> readable;
        auto loaded_stripe = load_stripe(meta, s, readable);
        if (!loaded_stripe) {
            return loaded_stripe.error();
        }
        Stripe shards = std::move(loaded_stripe).take();
        report.shards_checked += codec_.n();

        for (std::size_t i = 0; i < codec_.n(); ++i) {
            if (readable[i]) {
                continue;
            }
            const ShardKey key{meta.object, static_cast<std::uint32_t>(s),
                               static_cast<std::uint32_t>(i)};
            const auto& device = meta.devices[s][i];
            if (!store_.online(device) || !store_.exists(device, key)) {
                report.unreadable += 1;
            } else {
                report.checksum_failures += 1;
            }
        }

        const std::size_t have = shards.count_present();
        if (have < codec_.k()) {
            report.data_loss = true;
            report.stripes_at_risk += 1;
            continue;
        }
        if (codec_.n() - have >= codec_.m()) {
            report.stripes_at_risk += 1;
        }
        if (have == codec_.n()) {
            auto consistent = codec_.verify(shards);
            if (!consistent) {
                return consistent.error();
            }
            if (!consistent.value()) {
                // Checksums passed yet parity disagrees: a shard was rewritten with
                // a stale payload. Treat the parity as truth and rebuild it.
                report.parity_mismatches += 1;
                if (auto status = codec_.encode(shards); !status) {
                    return status.error();
                }
                for (std::size_t p = codec_.k(); p < codec_.n(); ++p) {
                    const ShardKey key{meta.object, static_cast<std::uint32_t>(s),
                                       static_cast<std::uint32_t>(p)};
                    if (auto status = store_.write(meta.devices[s][p], key,
                                                   std::span<const std::uint8_t>(shards.shards[p]));
                        status) {
                        report.shards_repaired += 1;
                    }
                }
            }
            continue;
        }

        if (auto status = codec_.reconstruct(shards); !status) {
            return status.error();
        }
        for (std::size_t i = 0; i < codec_.n(); ++i) {
            if (readable[i]) {
                continue;
            }
            std::string device = meta.devices[s][i];
            if (!store_.online(device)) {
                // The old home is gone: find a new one that keeps the rack cap.
                for (const auto& candidate : topology_.devices()) {
                    if (!store_.online(candidate.id)) {
                        continue;
                    }
                    std::vector<std::string> trial = meta.devices[s];
                    trial[i] = candidate.id;
                    if (check_placement(topology_, trial, policy).ok()) {
                        device = candidate.id;
                        meta.devices[s][i] = candidate.id;
                        manifest_changed = true;
                        break;
                    }
                }
            }
            const ShardKey key{meta.object, static_cast<std::uint32_t>(s),
                               static_cast<std::uint32_t>(i)};
            if (auto status =
                    store_.write(device, key, std::span<const std::uint8_t>(shards.shards[i]));
                status) {
                report.shards_repaired += 1;
                load_[device] += 1;
            }
        }
    }
    if (manifest_changed) {
        if (auto status = write_manifest(meta); !status) {
            return status.error();
        }
    }
    return report;
}

Result<ScrubReport> Archive::scrub_all() {
    ScrubReport total;
    for (const auto& name : objects()) {
        auto report = scrub(name);
        if (!report) {
            return report.error();
        }
        const ScrubReport& one = report.value();
        total.shards_checked += one.shards_checked;
        total.checksum_failures += one.checksum_failures;
        total.unreadable += one.unreadable;
        total.parity_mismatches += one.parity_mismatches;
        total.shards_repaired += one.shards_repaired;
        total.stripes_at_risk += one.stripes_at_risk;
        total.data_loss = total.data_loss || one.data_loss;
    }
    return total;
}

Result<std::size_t> Archive::evacuate_device(const std::string& device) {
    auto rack = topology_.rack_of(device);
    if (!rack) {
        return rack.error();
    }
    store_.take_offline(device);
    std::size_t moved = 0;
    for (const auto& name : objects()) {
        auto report = scrub(name);
        if (!report) {
            return report.error();
        }
        moved += report.value().shards_repaired;
    }
    return moved;
}

}  // namespace vault
