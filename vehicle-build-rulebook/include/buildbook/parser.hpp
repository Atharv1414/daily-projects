#pragma once
// Reads the rulebook language. See data/harrock_carrier.rules for an example of all of it.

#include <stdexcept>
#include <string>
#include <string_view>

#include "buildbook/rulebook.hpp"

namespace buildbook {

class ParseError : public std::runtime_error {
  public:
    ParseError(std::string message, std::size_t line, std::size_t column);
    [[nodiscard]] std::size_t line() const { return line_; }
    [[nodiscard]] std::size_t column() const { return column_; }

  private:
    std::size_t line_;
    std::size_t column_;
};

[[nodiscard]] Rulebook parse_rulebook(std::string_view text);
[[nodiscard]] Rulebook load_rulebook(const std::string& path);

// A list of option codes, separated by spaces or commas. Throws std::invalid_argument with the
// nearest known code if one is not in the rulebook.
[[nodiscard]] Selection parse_selection(const Rulebook& book, std::string_view codes);

}  // namespace buildbook
