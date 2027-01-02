#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace disclosure {

/// Index of a document inside its corpus. Every stage passes these instead of copying text.
using DocIndex = std::uint32_t;

/// One email as it was collected from one person's mailbox.
struct Document {
    std::string id;         ///< Document number given at collection, e.g. HD-000042.
    std::string custodian;  ///< Whose mailbox it came from.
    std::string from;
    std::vector<std::string> to;
    std::string subject;
    std::int64_t sent = 0;                 ///< Seconds since 1970, UTC.
    std::vector<std::string> attachments;  ///< Content hashes supplied by the collector.
    std::string coding;  ///< A reviewer's earlier decision: "", "disclose" or "privileged".
    std::string body;
};

using Corpus = std::vector<Document>;

/// Lower-cased address without display name or angle brackets.
[[nodiscard]] std::string normalise_address(std::string_view address);

}  // namespace disclosure
