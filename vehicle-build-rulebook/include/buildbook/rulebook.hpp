#pragma once
// The domain model: option families, rules with effective dates, and orders.

#include <chrono>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace buildbook {

using OptionId = std::uint32_t;
using FamilyId = std::uint32_t;
using RuleId = std::uint32_t;
using Date = std::chrono::year_month_day;

[[nodiscard]] std::optional<Date> parse_date(std::string_view iso);  // YYYY-MM-DD
[[nodiscard]] std::string to_string(Date date);

struct Option {
    std::string code;
    std::string name;
    std::int64_t mass_kg = 0;
    std::int64_t price_gbp = 0;
    FamilyId family = 0;
};

enum class Choice {
    One,       // exactly one must be picked: engine, wheelbase
    Optional,  // one or none: tow bar
    Any        // any number: accessories
};

struct Family {
    std::string code;
    std::string name;
    Choice choice = Choice::One;
    std::vector<OptionId> options;
};

// A condition on a vehicle. Trees are immutable and shared.
struct Expr;
using ExprPtr = std::shared_ptr<const Expr>;
struct Expr {
    enum class Kind { Option, Not, And, Or, Implies, Iff, AtMost, MassAtMost };
    Kind kind = Kind::Option;
    OptionId option = 0;
    std::vector<ExprPtr> children;
    std::int64_t limit = 0;  // AtMost: how many children. MassAtMost: kilograms.

    [[nodiscard]] static ExprPtr pick(OptionId id);
    [[nodiscard]] static ExprPtr negate(ExprPtr e);
    [[nodiscard]] static ExprPtr combine(Kind kind, std::vector<ExprPtr> children);
    [[nodiscard]] static ExprPtr at_most(std::int64_t limit, std::vector<ExprPtr> children);
    [[nodiscard]] static ExprPtr mass_at_most(std::int64_t kg);
};

struct Rule {
    std::string code;
    std::string reason;  // written for the person who placed the order
    ExprPtr condition;
    std::optional<Date> from;   // first day in force
    std::optional<Date> until;  // last day in force

    [[nodiscard]] bool active_on(Date date) const {
        return (!from || *from <= date) && (!until || date <= *until);
    }
};

struct Rulebook {
    std::string title;
    std::vector<Family> families;
    std::vector<Option> options;
    std::vector<Rule> rules;

    FamilyId add_family(std::string code, std::string name, Choice choice);
    OptionId add_option(FamilyId family, std::string code, std::string name,
                        std::int64_t mass_kg = 0, std::int64_t price_gbp = 0);

    [[nodiscard]] std::optional<OptionId> find_option(std::string_view code) const;
    [[nodiscard]] std::vector<RuleId> active_rules(Date date) const;
    [[nodiscard]] std::string to_text() const;  // parses back to the same rulebook
    [[nodiscard]] std::string to_text(const Expr& e) const;

  private:
    std::unordered_map<std::string, OptionId> by_code_;
};

// The options picked for one vehicle, as a flag for each option in the rulebook.
class Selection {
  public:
    Selection() = default;
    explicit Selection(std::size_t options) : picked_(options, 0) {}
    void set(OptionId id, bool on = true) { picked_[id] = on ? 1 : 0; }
    [[nodiscard]] bool has(OptionId id) const { return picked_[id] != 0; }
    [[nodiscard]] std::size_t size() const { return picked_.size(); }
    [[nodiscard]] std::vector<OptionId> ids() const;
    friend bool operator==(const Selection&, const Selection&) = default;

  private:
    std::vector<std::uint8_t> picked_;
};

// Direct evaluation, with no solver. Used for checking complete orders in bulk, and as the
// independent definition of what every rule means that the encoder is tested against.
[[nodiscard]] bool holds(const Rulebook& book, const Expr& e, const Selection& s);
[[nodiscard]] std::vector<FamilyId> broken_families(const Rulebook& book, const Selection& s);
[[nodiscard]] std::vector<RuleId> broken_rules(const Rulebook& book, const Selection& s,
                                               const std::vector<RuleId>& rules);
[[nodiscard]] std::int64_t mass_of(const Rulebook& book, const Selection& s);
[[nodiscard]] std::int64_t price_of(const Rulebook& book, const Selection& s);

}  // namespace buildbook
