#include "vault/result.hpp"

namespace vault {

std::string to_string(ErrorCode code) {
    switch (code) {
        case ErrorCode::kInvalidArgument:
            return "invalid argument";
        case ErrorCode::kNotFound:
            return "not found";
        case ErrorCode::kChecksumMismatch:
            return "checksum mismatch";
        case ErrorCode::kTooManyMissing:
            return "too many shards missing";
        case ErrorCode::kSingularMatrix:
            return "singular matrix";
        case ErrorCode::kPlacementImpossible:
            return "placement impossible";
        case ErrorCode::kIoFailure:
            return "I/O failure";
        case ErrorCode::kCorruptManifest:
            return "corrupt manifest";
    }
    return "unknown error";
}

}  // namespace vault
