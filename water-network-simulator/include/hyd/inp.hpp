#pragma once

#include <iosfwd>
#include <string>
#include <vector>

#include "hyd/network.hpp"

namespace hyd {

struct InpIssue {
    std::size_t line = 0;  ///< 1-based; 0 when the problem is not tied to one line
    std::string message;
};

struct InpResult {
    Network network;
    std::vector<InpIssue> errors;    ///< the model must not be used when this is not empty
    std::vector<InpIssue> warnings;  ///< sections or options that were ignored

    [[nodiscard]] bool ok() const { return errors.empty(); }
};

/// Reads the EPANET 2.2 text format (litres per second, Hazen-Williams). Every bad line is
/// reported, not just the first.
///
/// Two things EPANET has no section for are carried in comments it ignores, so the same file
/// still opens there:
///     ;@customers <node> <count>
///     ;@valve <pipe> <node>
[[nodiscard]] InpResult read_inp(std::istream& in);
[[nodiscard]] InpResult read_inp_file(const std::string& path);

void write_inp(std::ostream& out, const Network& network);

}  // namespace hyd
