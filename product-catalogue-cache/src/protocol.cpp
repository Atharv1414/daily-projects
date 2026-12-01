#include "pcc/protocol.hpp"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cstdio>
#include <type_traits>

namespace pcc {
namespace {

bool is_space(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

std::string_view trim(std::string_view text) {
    while (!text.empty() && is_space(text.front())) {
        text.remove_prefix(1);
    }
    while (!text.empty() && is_space(text.back())) {
        text.remove_suffix(1);
    }
    return text;
}

/// Splits off the first whitespace-delimited token; `rest` keeps everything after it.
std::string_view next_token(std::string_view& rest) {
    rest = trim(rest);
    const auto end = std::find_if(rest.begin(), rest.end(), is_space);
    const auto length = static_cast<std::size_t>(end - rest.begin());
    const std::string_view token = rest.substr(0, length);
    rest.remove_prefix(length);
    if (!rest.empty()) {
        rest.remove_prefix(1);  // one separator; further spaces belong to a SET value
    }
    return token;
}

std::string upper(std::string_view text) {
    std::string out(text);
    std::transform(out.begin(), out.end(), out.begin(), [](char c) {
        return static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    });
    return out;
}

ParseResult fail(std::string message) { return ParseResult{std::nullopt, std::move(message)}; }

std::optional<std::uint64_t> parse_u64(std::string_view text) {
    std::uint64_t value = 0;
    const auto [ptr, ec] = std::from_chars(text.data(), text.data() + text.size(), value);
    if (ec != std::errc{} || ptr != text.data() + text.size()) {
        return std::nullopt;
    }
    return value;
}

}  // namespace

ParseResult parse_command(std::string_view line) {
    std::string_view rest = line;
    const std::string verb = upper(next_token(rest));
    if (verb.empty()) {
        return fail("empty command");
    }
    const auto single_key = [&](auto make) -> ParseResult {
        const std::string_view key = next_token(rest);
        if (key.empty()) {
            return fail(verb + " needs a key");
        }
        if (!trim(rest).empty()) {
            return fail(verb + " takes exactly one key");
        }
        return ParseResult{make(std::string(key)), {}};
    };

    if (verb == "GET") {
        return single_key([](std::string k) { return Command{command::Get{std::move(k)}}; });
    }
    if (verb == "DEL") {
        return single_key([](std::string k) { return Command{command::Del{std::move(k)}}; });
    }
    if (verb == "TTL") {
        return single_key([](std::string k) { return Command{command::Ttl{std::move(k)}}; });
    }
    if (verb == "SET" || verb == "SETEX") {
        const std::string_view key = next_token(rest);
        if (key.empty()) {
            return fail(verb + " needs a key");
        }
        std::optional<std::uint64_t> ttl;
        if (verb == "SETEX") {
            const std::string_view ttl_text = next_token(rest);
            ttl = parse_u64(ttl_text);
            if (!ttl || *ttl == 0) {
                return fail("SETEX needs a positive TTL in milliseconds");
            }
        }
        const std::string_view value = trim(rest);
        if (value.empty()) {
            return fail(verb + " needs a value");
        }
        return ParseResult{Command{command::Set{std::string(key), std::string(value), ttl}}, {}};
    }
    if (verb == "STATS" || verb == "QUIT") {
        if (!trim(rest).empty()) {
            return fail(verb + " takes no arguments");
        }
        return verb == "STATS" ? ParseResult{Command{command::Stats{}}, {}}
                               : ParseResult{Command{command::Quit{}}, {}};
    }
    return fail("unknown command '" + verb + "'");
}

std::string format_stats(const CacheStats& stats) {
    char ratio[32];
    std::snprintf(ratio, sizeof ratio, "%.4f", stats.hit_ratio());
    std::string out;
    const auto line = [&](std::string_view name, std::uint64_t value) {
        out += std::string(name) + ' ' + std::to_string(value) + '\n';
    };
    line("entries", stats.entries);
    line("hits", stats.hits);
    line("misses", stats.misses);
    out += std::string("hit_ratio ") + ratio + '\n';
    line("stores", stats.stores);
    line("evictions", stats.evictions);
    line("expirations", stats.expirations);
    line("deletes", stats.deletes);
    line("oversize_rejections", stats.oversize_rejections);
    line("loads", stats.loads);
    line("coalesced_loads", stats.coalesced_loads);
    line("load_failures", stats.load_failures);
    return out;
}

std::string execute(ShardedCache& cache, const Command& cmd) {
    try {
        return std::visit(
            [&](const auto& c) -> std::string {
                using T = std::decay_t<decltype(c)>;
                if constexpr (std::is_same_v<T, command::Get>) {
                    const auto value = cache.get(c.key);
                    return value ? "$" + *value : "(nil)";
                } else if constexpr (std::is_same_v<T, command::Set>) {
                    switch (cache.put(c.key, c.value, c.ttl_ms)) {
                        case PutStatus::Stored:
                            return "+OK";
                        case PutStatus::Evicted:
                            return "+NOT_ADMITTED";
                        case PutStatus::TooLarge:
                            return "-ERR value larger than " +
                                   std::to_string(cache.config().max_value_bytes) + " bytes";
                    }
                    return "-ERR unknown put status";
                } else if constexpr (std::is_same_v<T, command::Del>) {
                    return cache.erase(c.key) ? ":1" : ":0";
                } else if constexpr (std::is_same_v<T, command::Ttl>) {
                    const auto ttl = cache.ttl_remaining(c.key);
                    if (!ttl) {
                        return ":-2";  // absent, as in Redis
                    }
                    return *ttl == 0 ? ":-1" : ":" + std::to_string(*ttl);
                } else if constexpr (std::is_same_v<T, command::Stats>) {
                    return format_stats(cache.stats()) + "END";
                } else {
                    return "+BYE";
                }
            },
            cmd);
    } catch (const CacheError& error) {
        return std::string("-ERR ") + error.what();
    }
}

}  // namespace pcc
