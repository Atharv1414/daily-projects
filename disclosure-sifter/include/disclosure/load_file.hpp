#pragma once

#include <iosfwd>
#include <stdexcept>
#include <string>
#include <vector>

#include "disclosure/corpus.hpp"

namespace disclosure {

/// A load file that cannot be trusted. The message names the line.
class LoadFileError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

/// Reads the Concordance-style load file that legal teams exchange: one record a line, each value
/// wrapped in the letter thorn, values separated by 0x14, and line breaks inside text written as
/// the registered-trade-mark sign. Columns may come in any order.
///
/// Nothing is guessed: a missing column, a repeated document number or a bad date is an error,
/// because a silently skipped document could be one that the court expects to see.
[[nodiscard]] Corpus read_load_file(std::istream& in);

void write_load_file(std::ostream& out, const Corpus& corpus);

/// Writes any table in the same format, so results can be loaded back over the originals.
void write_rows(std::ostream& out, const std::vector<std::vector<std::string>>& rows);

}  // namespace disclosure
