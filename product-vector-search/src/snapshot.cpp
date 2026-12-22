#include "pvs/snapshot.hpp"

#include <array>
#include <bit>
#include <cstring>
#include <fstream>
#include <string>
#include <type_traits>

namespace pvs {

// The file is little-endian. Both CI and the development machines are, so no byte swapping.
static_assert(std::endian::native == std::endian::little);

namespace {

constexpr std::array<char, 8> kMagic{'P', 'V', 'S', 'N', 'A', 'P', '0', '1'};

constexpr std::array<std::uint32_t, 256> make_crc_table() {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t value = i;
        for (int bit = 0; bit < 8; ++bit) {
            value = (value & 1U) != 0 ? (value >> 1U) ^ 0xEDB88320U : value >> 1U;
        }
        table[i] = value;
    }
    return table;
}
constexpr auto kCrcTable = make_crc_table();

template <typename T>
concept Plain = std::is_trivially_copyable_v<T> && !std::is_pointer_v<T>;

/// Collects one section, then writes it as length, CRC, bytes.
class SectionWriter {
  public:
    template <Plain T>
    void value(const T& v) {
        const auto bytes = std::as_bytes(std::span(&v, 1));
        buffer_.insert(buffer_.end(), bytes.begin(), bytes.end());
    }
    template <Plain T>
    void array(const std::vector<T>& values) {
        value(static_cast<std::uint64_t>(values.size()));
        const auto bytes = std::as_bytes(std::span(values));
        buffer_.insert(buffer_.end(), bytes.begin(), bytes.end());
    }
    void flush(std::ostream& out) {
        const auto length = static_cast<std::uint64_t>(buffer_.size());
        const std::uint32_t crc = crc32(buffer_);
        put(out, &length, sizeof(length));
        put(out, &crc, sizeof(crc));
        put(out, buffer_.data(), buffer_.size());
        buffer_.clear();
    }
    static void put(std::ostream& out, const void* data, std::size_t size) {
        out.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
    }

  private:
    std::vector<std::byte> buffer_;
};

/// Reads one section, checking the checksum first and every length against what is left.
class SectionReader {
  public:
    SectionReader(std::istream& in, std::uint64_t& remaining) {
        std::uint64_t length = 0;
        std::uint32_t crc = 0;
        if (remaining < sizeof(length) + sizeof(crc)) {
            throw SnapshotError("snapshot is truncated");
        }
        get(in, &length, sizeof(length));
        get(in, &crc, sizeof(crc));
        remaining -= sizeof(length) + sizeof(crc);
        if (length > remaining) {
            throw SnapshotError("snapshot is truncated");
        }
        remaining -= length;
        buffer_.resize(length);
        get(in, buffer_.data(), length);
        if (crc32(buffer_) != crc) {
            throw SnapshotError("snapshot checksum does not match");
        }
    }

    template <Plain T>
    [[nodiscard]] T value() {
        T out{};
        take(&out, sizeof(T));
        return out;
    }
    template <Plain T>
    [[nodiscard]] std::vector<T> array() {
        const auto count = value<std::uint64_t>();
        if (count > (buffer_.size() - at_) / sizeof(T)) {
            throw SnapshotError("snapshot array runs past its section");
        }
        std::vector<T> out(count);
        take(out.data(), count * sizeof(T));
        return out;
    }
    void finish() const {
        if (at_ != buffer_.size()) {
            throw SnapshotError("snapshot section has unexpected bytes");
        }
    }

  private:
    static void get(std::istream& in, void* data, std::size_t size) {
        if (!in.read(static_cast<char*>(data), static_cast<std::streamsize>(size))) {
            throw SnapshotError("snapshot is truncated");
        }
    }
    void take(void* out, std::size_t size) {
        if (size > buffer_.size() - at_) {
            throw SnapshotError("snapshot section is too short");
        }
        if (size > 0) {
            std::memcpy(out, buffer_.data() + at_, size);
        }
        at_ += size;
    }

    std::vector<std::byte> buffer_;
    std::size_t at_ = 0;
};

void write_all(const IndexState& state, std::ostream& out) {
    SectionWriter section;
    SectionWriter::put(out, kMagic.data(), kMagic.size());

    const auto& graph = state.graph.data();
    section.value(static_cast<std::uint64_t>(state.config.dim));
    section.value(static_cast<std::uint64_t>(state.ids.size()));
    section.value(static_cast<std::uint8_t>(state.config.quantised ? 1 : 0));
    section.value(graph.params.max_links);
    section.value(graph.params.build_breadth);
    section.value(graph.params.seed);
    section.value(state.codes ? state.codes->quantizer().low() : 0.0F);
    section.value(state.codes ? state.codes->quantizer().step() : 0.0F);
    section.flush(out);

    section.array(state.ids);
    for (NodeId slot = 0; slot < state.ids.size(); ++slot) {
        const Attributes row = state.attributes.get(slot);
        section.value(row.category);
        section.value(row.brand);
        section.value(row.price_pence);
        section.value(static_cast<std::uint8_t>(row.in_stock ? 1 : 0));
        section.value(static_cast<std::uint8_t>(state.attributes.live(slot) ? 1 : 0));
    }
    section.flush(out);

    section.array(state.vectors.raw());
    section.flush(out);

    section.value(graph.entry);
    section.array(graph.levels);
    section.array(graph.linked);
    section.array(graph.ground);
    for (const auto& links : graph.upper) {
        if (!links.empty()) {
            section.array(links);
        }
    }
    section.flush(out);
}

IndexState read_all(std::istream& in, std::uint64_t remaining) {
    std::array<char, 8> magic{};
    if (!in.read(magic.data(), static_cast<std::streamsize>(magic.size())) || magic != kMagic) {
        throw SnapshotError("not a snapshot of a supported version");
    }
    remaining -= magic.size();

    SectionReader header(in, remaining);
    EngineConfig config;
    config.dim = header.value<std::uint64_t>();
    const auto rows = header.value<std::uint64_t>();
    config.quantised = header.value<std::uint8_t>() != 0;
    config.graph.max_links = header.value<std::uint32_t>();
    config.graph.build_breadth = header.value<std::uint32_t>();
    config.graph.seed = header.value<std::uint64_t>();
    const auto low = header.value<float>();
    const auto step = header.value<float>();
    header.finish();
    IndexState state(config);

    SectionReader table(in, remaining);
    state.ids = table.array<ProductId>();
    if (state.ids.size() != rows) {
        throw SnapshotError("snapshot row counts disagree");
    }
    for (NodeId slot = 0; slot < rows; ++slot) {
        Attributes row;
        row.category = table.value<std::uint16_t>();
        row.brand = table.value<std::uint16_t>();
        row.price_pence = table.value<std::int32_t>();
        row.in_stock = table.value<std::uint8_t>() != 0;
        state.attributes.put(slot, row);
        if (table.value<std::uint8_t>() == 0) {
            state.attributes.kill(slot);
        }
    }
    table.finish();

    SectionReader vectors(in, remaining);
    const auto raw = vectors.array<float>();
    vectors.finish();
    if (raw.size() / config.dim != rows || raw.size() % config.dim != 0) {
        throw SnapshotError("snapshot row counts disagree");
    }
    state.vectors.reserve(rows);
    for (std::size_t row = 0; row < rows; ++row) {
        state.vectors.push_back(std::span(raw).subspan(row * config.dim, config.dim));
    }

    SectionReader links(in, remaining);
    GraphData graph;
    graph.params = config.graph;
    graph.entry = links.value<NodeId>();
    graph.levels = links.array<std::uint8_t>();
    graph.linked = links.array<std::uint8_t>();
    graph.ground = links.array<NodeId>();
    if (graph.levels.size() != rows) {
        throw SnapshotError("snapshot row counts disagree");
    }
    for (const std::uint8_t level : graph.levels) {
        graph.upper.push_back(level > 0 ? links.array<NodeId>() : std::vector<NodeId>{});
    }
    links.finish();
    if (remaining != 0) {
        throw SnapshotError("snapshot has unexpected bytes at the end");
    }
    state.graph = HnswGraph(std::move(graph));
    for (NodeId slot = 0; slot < rows; ++slot) {
        if (state.attributes.live(slot) && !state.graph.linked(slot)) {
            throw SnapshotError("a live product is missing from the graph");
        }
    }

    if (config.quantised && rows > 0) {
        if (!(step > 0.0F)) {
            throw SnapshotError("snapshot has an invalid quantiser");
        }
        // Codes follow from the vectors, so they are recomputed instead of stored.
        state.codes.emplace(config.dim, ScalarQuantizer{low, step});
        for (NodeId slot = 0; slot < rows; ++slot) {
            state.codes->put(slot, state.vectors.view(slot));
        }
    }
    return state;
}

}  // namespace

std::uint32_t crc32(std::span<const std::byte> bytes) noexcept {
    std::uint32_t crc = 0xFFFFFFFFU;
    for (const std::byte byte : bytes) {
        crc = kCrcTable[(crc ^ std::to_integer<std::uint32_t>(byte)) & 0xFFU] ^ (crc >> 8U);
    }
    return ~crc;
}

void write_snapshot(const IndexState& state, const std::filesystem::path& path) {
    std::filesystem::path temporary = path;
    temporary += ".tmp";
    {
        std::ofstream out(temporary, std::ios::binary | std::ios::trunc);
        if (!out) {
            throw SnapshotError("cannot write " + temporary.string());
        }
        write_all(state, out);
        out.flush();
        if (!out) {
            std::error_code ignored;
            std::filesystem::remove(temporary, ignored);
            throw SnapshotError("cannot write " + temporary.string());
        }
    }
    std::filesystem::rename(temporary, path);
}

IndexState read_snapshot(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        throw SnapshotError("cannot open " + path.string());
    }
    try {
        return read_all(in, std::filesystem::file_size(path));
    } catch (const std::invalid_argument& error) {
        throw SnapshotError(std::string("snapshot is inconsistent: ") + error.what());
    }
}

}  // namespace pvs
