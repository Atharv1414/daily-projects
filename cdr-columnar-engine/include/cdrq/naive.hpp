// Reference interpreter: row-at-a-time, boxed Values, three-valued logic evaluated directly
// on the AST. It is deliberately simple so it can serve as a test oracle for the vectorised
// engine and as the "before" baseline in benchmarks.
#pragma once

#include <string_view>

#include "cdrq/executor.hpp"

namespace cdrq {

[[nodiscard]] ResultSet execute_naive(const Table& table, std::string_view table_name,
                                      std::string_view sql);

}  // namespace cdrq
