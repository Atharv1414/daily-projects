#include "disclosure/text.hpp"

#include <algorithm>
#include <cstring>

namespace disclosure {
namespace {

constexpr std::uint64_t kSecret0 = 0xa0761d6478bd642fULL;
constexpr std::uint64_t kSecret1 = 0xe7037ed1a0b428dbULL;

/// 64x64 to 128-bit multiply, folded. Written with 32-bit halves to stay within standard C++.
constexpr std::uint64_t fold_multiply(std::uint64_t a, std::uint64_t b) noexcept {
    const std::uint64_t a_hi = a >> 32;
    const std::uint64_t a_lo = a & 0xffffffffULL;
    const std::uint64_t b_hi = b >> 32;
    const std::uint64_t b_lo = b & 0xffffffffULL;
    const std::uint64_t low = a_lo * b_lo;
    const std::uint64_t mid1 = a_hi * b_lo + (low >> 32);
    const std::uint64_t mid2 = a_lo * b_hi + (mid1 & 0xffffffffULL);
    const std::uint64_t high = a_hi * b_hi + (mid1 >> 32) + (mid2 >> 32);
    return high ^ ((mid2 << 32) | (low & 0xffffffffULL));
}

constexpr bool is_digit(char c) noexcept { return c >= '0' && c <= '9'; }

constexpr bool is_word_char(char c) noexcept {
    return is_digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '$' ||
           c == '%' || static_cast<unsigned char>(c) >= 0x80;
}

/// Typographic characters that mail programs swap in. Returns bytes consumed, or 0.
/// `joins` is true for apostrophes, which sit inside a word.
std::size_t typographic(std::string_view rest, bool& joins) noexcept {
    joins = false;
    if (rest.starts_with("\xC2\xA0")) return 2;  // no-break space
    if (rest.size() >= 3 && rest.starts_with("\xE2\x80")) {
        const auto last = static_cast<unsigned char>(rest[2]);
        if (last == 0x98 || last == 0x99) {  // single quotation marks
            joins = true;
            return 3;
        }
        // Dashes, double quotation marks, bullets and ellipses only separate words.
        if ((last >= 0x90 && last <= 0x9F) || last == 0xA2 || last == 0xA6) return 3;
    }
    return 0;
}

}  // namespace

std::string_view trim(std::string_view text) noexcept {
    constexpr std::string_view kSpace = " \t\r\n";
    const auto first = text.find_first_not_of(kSpace);
    if (first == std::string_view::npos) return {};
    return text.substr(first, text.find_last_not_of(kSpace) - first + 1);
}

std::vector<std::string> words(std::string_view text) {
    std::vector<std::string> out;
    std::string current;
    const auto finish = [&] {
        if (!current.empty()) out.push_back(std::move(current));
        current.clear();
    };
    for (std::size_t i = 0; i < text.size();) {
        bool joins = false;
        if (const auto used = typographic(text.substr(i), joins); used != 0) {
            if (!joins) finish();
            i += used;
            continue;
        }
        const char c = text[i];
        if (is_word_char(c)) {
            current.push_back(ascii_lower(c));
        } else if (c == '-' && current.empty() && i + 1 < text.size() && is_digit(text[i + 1])) {
            current.push_back('-');  // "-5" is not "5"
        } else if (c != '\'') {
            finish();
        }
        ++i;
    }
    finish();
    return out;
}

std::uint64_t combine(std::uint64_t a, std::uint64_t b) noexcept {
    return fold_multiply(a ^ kSecret0, b ^ kSecret1);
}

std::uint64_t hash_bytes(std::string_view bytes, std::uint64_t seed) noexcept {
    std::uint64_t state = combine(seed, bytes.size());
    while (!bytes.empty()) {
        std::uint64_t block = 0;
        const auto take = std::min<std::size_t>(8, bytes.size());
        std::memcpy(&block, bytes.data(), take);
        state = combine(state ^ block, bytes.size());
        bytes.remove_prefix(take);
    }
    return combine(state, seed + 1);
}

std::uint64_t hash_words(const std::vector<std::string>& tokens) noexcept {
    std::uint64_t state = tokens.size();
    for (const auto& token : tokens) state = combine(state, hash_bytes(token));
    return state;
}

std::vector<std::uint64_t> shingles(const std::vector<std::string>& tokens, std::size_t width) {
    std::vector<std::uint64_t> out;
    if (width == 0 || tokens.size() < width) return out;
    std::vector<std::uint64_t> hashed;
    hashed.reserve(tokens.size());
    for (const auto& token : tokens) hashed.push_back(hash_bytes(token));
    out.reserve(tokens.size() - width + 1);
    for (std::size_t i = 0; i + width <= hashed.size(); ++i) {
        std::uint64_t state = width;
        for (std::size_t j = 0; j < width; ++j) state = combine(state, hashed[i + j]);
        out.push_back(state);
    }
    std::ranges::sort(out);
    const auto tail = std::ranges::unique(out);
    out.erase(tail.begin(), tail.end());
    return out;
}

double jaccard(const std::vector<std::uint64_t>& a, const std::vector<std::uint64_t>& b) noexcept {
    std::size_t shared = 0;
    for (std::size_t i = 0, j = 0; i < a.size() && j < b.size();) {
        if (a[i] == b[j]) {
            ++shared;
            ++i;
            ++j;
        } else if (a[i] < b[j]) {
            ++i;
        } else {
            ++j;
        }
    }
    const auto all = a.size() + b.size() - shared;
    return all == 0 ? 0.0 : static_cast<double>(shared) / static_cast<double>(all);
}

}  // namespace disclosure
