#pragma once

#include <stdexcept>
#include <string>

namespace sbr {

/// Bad input: a malformed trade, quote or file.
class InputError : public std::invalid_argument {
  public:
    using std::invalid_argument::invalid_argument;
};

/// The curve could not be fitted to the quotes.
class CalibrationError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

}  // namespace sbr
