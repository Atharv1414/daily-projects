#include "disclosure/corpus.hpp"

#include <algorithm>

#include "disclosure/text.hpp"

namespace disclosure {

std::string normalise_address(std::string_view address) {
    const auto open = address.rfind('<');
    if (open != std::string_view::npos) {
        const auto close = address.find('>', open);
        address = address.substr(
            open + 1, close == std::string_view::npos ? std::string_view::npos : close - open - 1);
    }
    std::string out{trim(address)};
    std::ranges::transform(out, out.begin(), ascii_lower);
    return out;
}

}  // namespace disclosure
