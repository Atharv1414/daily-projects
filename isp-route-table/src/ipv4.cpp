#include "rte/ipv4.hpp"

#include <charconv>

namespace rte {

namespace {

Result<unsigned> parse_octet(std::string_view part) {
    if (part.empty() || part.size() > 3) {
        return make_error("octet must have 1-3 digits");
    }
    if (part.size() > 1 && part.front() == '0') {
        return make_error("octet has a leading zero");
    }
    unsigned value = 0;
    const auto* end = part.data() + part.size();
    const auto [ptr, ec] = std::from_chars(part.data(), end, value);
    if (ec != std::errc{} || ptr != end) {
        return make_error("octet is not a decimal number");
    }
    if (value > 255) {
        return make_error("octet is greater than 255");
    }
    return value;
}

}  // namespace

Result<Addr> parse_addr(std::string_view text) {
    Addr addr = 0;
    std::size_t start = 0;
    for (int i = 0; i < 4; ++i) {
        const auto dot = text.find('.', start);
        const bool last = (i == 3);
        if (last != (dot == std::string_view::npos)) {
            return make_error("address must have exactly four octets: '" + std::string(text) + "'");
        }
        const auto part = text.substr(start, last ? std::string_view::npos : dot - start);
        auto octet = parse_octet(part);
        if (!octet) {
            return make_error(octet.error().message + ": '" + std::string(text) + "'");
        }
        addr = (addr << 8) | *octet;
        start = dot + 1;
    }
    return addr;
}

Result<Prefix> parse_prefix(std::string_view text) {
    const auto slash = text.find('/');
    if (slash == std::string_view::npos) {
        return make_error("prefix needs a '/length': '" + std::string(text) + "'");
    }
    auto addr = parse_addr(text.substr(0, slash));
    if (!addr) {
        return addr.error();
    }
    const auto len_text = text.substr(slash + 1);
    int length = -1;
    const auto* end = len_text.data() + len_text.size();
    const auto [ptr, ec] = std::from_chars(len_text.data(), end, length);
    if (len_text.empty() || ec != std::errc{} || ptr != end || length < 0 || length > 32) {
        return make_error("prefix length must be 0-32: '" + std::string(text) + "'");
    }
    if ((*addr & ~mask_for(length)) != 0) {
        return make_error("prefix has host bits set: '" + std::string(text) + "'");
    }
    return Prefix{*addr, length};
}

std::string format_addr(Addr addr) {
    std::string out;
    out.reserve(15);
    for (int shift = 24; shift >= 0; shift -= 8) {
        out += std::to_string((addr >> shift) & 0xFFU);
        if (shift > 0) {
            out += '.';
        }
    }
    return out;
}

std::string format_prefix(const Prefix& prefix) {
    return format_addr(prefix.network) + "/" + std::to_string(prefix.length);
}

}  // namespace rte
