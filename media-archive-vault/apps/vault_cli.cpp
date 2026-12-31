/// vault: the command line over the archive.
///
///   vault demo        store three programmes, survive a rack outage, scrub bit rot
///   vault bench       encode / decode / reconstruct throughput
///   vault durability  Monte Carlo against the closed form, scheme by scheme

#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <span>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

#include "vault/archive.hpp"
#include "vault/codec.hpp"
#include "vault/durability.hpp"
#include "vault/media.hpp"

namespace {

using Clock = std::chrono::steady_clock;

double seconds_since(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

std::string human_bytes(std::uint64_t bytes) {
    static const char* units[] = {"B", "KiB", "MiB", "GiB"};
    double value = static_cast<double>(bytes);
    int unit = 0;
    while (value >= 1024.0 && unit < 3) {
        value /= 1024.0;
        ++unit;
    }
    std::ostringstream out;
    out << std::fixed << std::setprecision(value < 10.0 ? 2 : 1) << value << ' ' << units[unit];
    return out.str();
}

std::size_t option(std::span<const std::string> args, std::string_view name, std::size_t fallback) {
    for (std::size_t i = 0; i + 1 < args.size(); ++i) {
        if (args[i] == name) {
            return static_cast<std::size_t>(std::strtoull(args[i + 1].c_str(), nullptr, 10));
        }
    }
    return fallback;
}

int run_demo(std::span<const std::string> args) {
    const auto root = std::filesystem::temp_directory_path() / "vault-demo";
    std::error_code ec;
    std::filesystem::remove_all(root, ec);

    vault::ArchiveConfig config;
    config.k = 8;
    config.m = 4;
    config.shard_size = 256U << 10;
    config.max_shards_per_rack = 1;
    const auto topology = vault::Topology::grid(12, 2);

    auto opened = vault::Archive::open(root, topology, config);
    if (!opened) {
        std::cerr << "cannot open archive: " << opened.error().describe() << '\n';
        return 1;
    }
    vault::Archive archive = std::move(opened).take();

    std::cout << "Riverside Archive  —  8 + 4 Reed-Solomon, 256 KiB shards, 12 racks x 2 disks\n\n";

    const std::size_t megabytes = option(args, "--mb", 24);
    struct Programme {
        std::string name;
        std::uint64_t seed;
        std::size_t bytes;
    };
    const std::vector<Programme> programmes{
        {"news-at-six-2026-12-31.mxf", 11, megabytes * (1U << 20)},
        {"coast-to-coast-ep04.mxf", 22, (megabytes / 2) * (1U << 20) + 7777},
        {"schools-maths-y5-trail.mxf", 33, 3U << 20},
    };

    for (const auto& programme : programmes) {
        const auto data = vault::synthetic_programme(
            vault::ProgrammeSpec{programme.seed, programme.bytes, 64U << 10, 12});
        const auto start = Clock::now();
        auto report = archive.put(programme.name, std::span<const std::uint8_t>(data));
        const double elapsed = seconds_since(start);
        if (!report) {
            std::cerr << "put failed: " << report.error().describe() << '\n';
            return 1;
        }
        std::cout << "  stored " << programme.name << "  "
                  << human_bytes(report.value().logical_bytes) << " -> "
                  << human_bytes(report.value().stored_bytes) << " across " << report.value().shards
                  << " shards (" << std::fixed << std::setprecision(2) << report.value().overhead()
                  << "x, " << std::setprecision(1)
                  << static_cast<double>(programme.bytes) / (1U << 20) / elapsed << " MiB/s)\n";
    }

    std::cout << "\n  a rack loses power and three more disks die with it\n";
    // const char* rather than const std::string&: a braced list of literals would
    // bind each element to a temporary string, which GCC rightly refuses.
    for (const char* device : {"r1d1", "r2d1", "r3d2", "r4d1"}) {
        archive.store().take_offline(device);
    }
    const auto& name = programmes.front().name;
    const auto expected = vault::synthetic_programme(
        vault::ProgrammeSpec{programmes.front().seed, programmes.front().bytes, 64U << 10, 12});
    const auto start = Clock::now();
    auto fetched = archive.get(name);
    const double elapsed = seconds_since(start);
    if (!fetched) {
        std::cerr << "read failed: " << fetched.error().describe() << '\n';
        return 1;
    }
    std::cout << "  read " << name << " with 4 of 12 disks down: "
              << (fetched.value() == expected ? "byte for byte identical" : "MISMATCH") << ", "
              << archive.last_read_reconstructions() << " shards reconstructed, "
              << std::setprecision(1)
              << static_cast<double>(fetched.value().size()) / (1U << 20) / elapsed << " MiB/s\n";

    std::cout << "\n  bit rot: flipping a bit in a healthy shard\n";
    const vault::ShardKey rotten{name, 0, 5};
    auto manifest = archive.manifest(name);
    if (manifest) {
        const auto& device = manifest.value().devices[0][5];
        if (auto status = archive.store().damage(device, rotten, 1024); !status) {
            std::cerr << "could not damage the shard: " << status.error().describe() << '\n';
        }
    }

    auto scrub = archive.scrub(name);
    if (!scrub) {
        std::cerr << "scrub failed: " << scrub.error().describe() << '\n';
        return 1;
    }
    std::cout << "  scrub: " << scrub.value().shards_checked << " shards checked, "
              << scrub.value().checksum_failures << " failed checksum, " << scrub.value().unreadable
              << " unreadable, " << scrub.value().shards_repaired << " rebuilt elsewhere, "
              << scrub.value().stripes_at_risk << " stripe(s) still short of parity\n";

    auto after = archive.get(name);
    std::cout << "  read again after repair: "
              << (after && after.value() == expected ? "byte for byte identical" : "MISMATCH")
              << ", " << (after ? archive.last_read_reconstructions() : 0)
              << " shards reconstructed\n";

    std::cout << "\n  on disk: " << human_bytes(archive.bytes_on_disk()) << " for "
              << human_bytes(programmes[0].bytes + programmes[1].bytes + programmes[2].bytes)
              << " of programme\n";
    std::filesystem::remove_all(root, ec);
    return 0;
}

int run_bench(std::span<const std::string> args) {
    const std::size_t megabytes = option(args, "--mb", 64);
    const std::size_t shard_size = option(args, "--shard-kib", 256) * 1024;
    auto codec = vault::ReedSolomon::create(option(args, "--k", 8), option(args, "--m", 4));
    if (!codec) {
        std::cerr << codec.error().describe() << '\n';
        return 1;
    }
    const vault::ReedSolomon rs = std::move(codec).take();

    const std::size_t per_stripe = rs.k() * shard_size;
    const std::size_t stripes = std::max<std::size_t>(1, megabytes * (1U << 20) / per_stripe);
    const auto data =
        vault::synthetic_programme(vault::ProgrammeSpec{7, stripes * per_stripe, 64U << 10, 12});
    const double mib = static_cast<double>(data.size()) / (1U << 20);

    std::cout << "stripe " << rs.k() << "+" << rs.m() << ", shard " << shard_size / 1024 << " KiB, "
              << stripes << " stripes, " << std::fixed << std::setprecision(1) << mib << " MiB\n\n";

    std::vector<vault::Stripe> prepared;
    prepared.reserve(stripes);
    for (std::size_t s = 0; s < stripes; ++s) {
        auto stripe = rs.split(
            std::span<const std::uint8_t>(data).subspan(s * per_stripe, per_stripe), shard_size);
        prepared.push_back(std::move(stripe).take());
    }

    auto start = Clock::now();
    for (auto& stripe : prepared) {
        if (auto status = rs.encode(stripe); !status) {
            std::cerr << status.error().describe() << '\n';
            return 1;
        }
    }
    const double encode_seconds = seconds_since(start);
    std::cout << "  encode              " << std::setprecision(0) << mib / encode_seconds
              << " MiB/s\n";

    for (std::size_t lost = 1; lost <= rs.m(); ++lost) {
        std::vector<vault::Stripe> damaged = prepared;
        for (auto& stripe : damaged) {
            for (std::size_t i = 0; i < lost; ++i) {
                stripe.present[i] = false;
            }
        }
        start = Clock::now();
        for (auto& stripe : damaged) {
            if (auto status = rs.reconstruct(stripe); !status) {
                std::cerr << status.error().describe() << '\n';
                return 1;
            }
        }
        const double seconds = seconds_since(start);
        std::cout << "  rebuild " << lost << " of " << rs.n() << " shards  " << std::setprecision(0)
                  << mib / seconds << " MiB/s\n";
    }

    start = Clock::now();
    std::uint64_t sink = 0;
    for (const auto& stripe : prepared) {
        auto joined = rs.join(stripe, per_stripe);
        sink += joined.ok() ? joined.value().size() : 0;
    }
    const double read_seconds = seconds_since(start);
    std::cout << "  read, no failures   " << std::setprecision(0) << mib / read_seconds
              << " MiB/s (" << human_bytes(sink) << " copied, no field arithmetic)\n";
    return 0;
}

void durability_table(const std::vector<vault::Scheme>& schemes,
                      const vault::DurabilityParams& params, std::uint64_t iterations,
                      bool show_simulation) {
    std::cout << "  scheme               overhead     closed form";
    if (show_simulation) {
        std::cout << "   simulated   losses";
    }
    std::cout << '\n';
    for (const auto& scheme : schemes) {
        std::cout << "  " << std::left << std::setw(20) << scheme.name << std::right << std::setw(7)
                  << std::fixed << std::setprecision(2) << scheme.overhead() << "x" << std::setw(16)
                  << std::scientific << std::setprecision(2)
                  << vault::analytic_stripe_loss(scheme, params);
        if (show_simulation) {
            const auto estimate = vault::simulate_durability(scheme, params, iterations, 20261231);
            std::cout << std::setw(12) << std::scientific << std::setprecision(2)
                      << estimate.stripe_loss_probability << std::setw(9) << std::fixed
                      << estimate.loss_events;
        }
        std::cout << '\n';
    }
}

int run_durability(std::span<const std::string> args) {
    const auto iterations = static_cast<std::uint64_t>(option(args, "--iterations", 2'000'000));
    const std::vector<vault::Scheme> schemes{vault::Scheme::replication(2),
                                             vault::Scheme::replication(3),
                                             vault::Scheme{"6+3 erasure code", 6, 3},
                                             vault::Scheme{"8+4 erasure code", 8, 4},
                                             vault::Scheme{"10+4 erasure code", 10, 4},
                                             vault::Scheme{"16+4 erasure code", 16, 4}};

    vault::DurabilityParams fleet;
    fleet.annual_failure_rate = static_cast<double>(option(args, "--afr-permille", 20)) / 1000.0;
    fleet.repair_hours = static_cast<double>(option(args, "--repair-hours", 12));

    std::cout << "As the fleet actually runs: disk AFR " << std::fixed << std::setprecision(1)
              << fleet.annual_failure_rate * 100 << "%, repair window " << std::setprecision(0)
              << fleet.repair_hours << " h.\n"
              << "Losses are far too rare to simulate here, so only the closed form is shown.\n\n";
    durability_table(schemes, fleet, iterations, false);

    // A simulation nobody can check is worthless, so the same two methods are put
    // side by side where failures are common enough to count: a deliberately awful
    // fleet, 20% of disks a year and a repair that takes two months.
    const vault::DurabilityParams stress{0.2, 1460.0};
    std::cout << "\nStress check: AFR " << std::fixed << std::setprecision(0)
              << stress.annual_failure_rate * 100 << "%, repair window " << stress.repair_hours
              << " h, " << iterations << " simulated stripe-years each.\n\n";
    durability_table(schemes, stress, iterations, true);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    std::vector<std::string> args(argv + 1, argv + argc);
    const std::string command = args.empty() ? "demo" : args.front();
    const std::span<const std::string> rest(args.begin() + (args.empty() ? 0 : 1), args.end());

    if (command == "demo") {
        return run_demo(rest);
    }
    if (command == "bench") {
        return run_bench(rest);
    }
    if (command == "durability") {
        return run_durability(rest);
    }
    std::cerr << "usage: vault [demo|bench|durability] [options]\n";
    return 2;
}
