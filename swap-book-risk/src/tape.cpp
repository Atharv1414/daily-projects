#include "sbr/tape.hpp"

#include <algorithm>

namespace sbr {

Var Tape::input(double value) { return {value, record(kConstant, 0.0, kConstant, 0.0)}; }

void Tape::backward(const Var& result, double seed) {
    adjoints_.assign(nodes_.size(), 0.0);
    if (result.is_constant()) return;
    adjoints_[result.node()] = seed;
    for (std::size_t i = std::size_t{result.node()} + 1; i-- > 0;) {
        const double adjoint = adjoints_[i];
        if (adjoint == 0.0) continue;
        const Node& node = nodes_[i];
        if (node.a != kConstant) adjoints_[node.a] += adjoint * node.da;
        if (node.b != kConstant) adjoints_[node.b] += adjoint * node.db;
    }
}

double Tape::adjoint(const Var& x) const {
    return x.is_constant() || x.node() >= adjoints_.size() ? 0.0 : adjoints_[x.node()];
}

}  // namespace sbr
