#include "buildbook/parser.hpp"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <fstream>
#include <sstream>
#include <unordered_set>

namespace buildbook {

ParseError::ParseError(std::string message, std::size_t line, std::size_t column)
    : std::runtime_error("line " + std::to_string(line) + ", column " + std::to_string(column) +
                         ": " + message),
      line_(line),
      column_(column) {}

namespace {

enum class Token { Word, Text, Symbol, End };

struct Lexeme {
    Token kind = Token::End;
    std::string text;
    std::size_t line = 1;
    std::size_t column = 1;
};

[[nodiscard]] bool word_char(char c) {
    return std::isalnum(static_cast<unsigned char>(c)) != 0 || c == '_' || c == '.';
}

[[nodiscard]] std::vector<Lexeme> tokenise(std::string_view source) {
    std::vector<Lexeme> out;
    std::size_t line = 1;
    std::size_t line_start = 0;
    std::size_t i = 0;
    while (i < source.size()) {
        const char c = source[i];
        const std::size_t column = i - line_start + 1;
        if (c == '\n') {
            ++line;
            line_start = ++i;
        } else if (std::isspace(static_cast<unsigned char>(c)) != 0) {
            ++i;
        } else if (c == '#') {
            while (i < source.size() && source[i] != '\n') ++i;
        } else if (c == '"') {
            const std::size_t end = source.find_first_of("\"\n", i + 1);
            if (end == std::string_view::npos || source[end] == '\n') {
                throw ParseError("this text has no closing quote", line, column);
            }
            out.push_back(
                {Token::Text, std::string(source.substr(i + 1, end - i - 1)), line, column});
            i = end + 1;
        } else if (word_char(c)) {
            // A hyphen joins a word only between digits, so dates are one word and "->" is not
            // eaten.
            std::size_t end = i;
            while (end < source.size() &&
                   (word_char(source[end]) ||
                    (source[end] == '-' && end + 1 < source.size() &&
                     std::isdigit(static_cast<unsigned char>(source[end - 1])) != 0 &&
                     std::isdigit(static_cast<unsigned char>(source[end + 1])) != 0))) {
                ++end;
            }
            out.push_back({Token::Word, std::string(source.substr(i, end - i)), line, column});
            i = end;
        } else {
            static constexpr std::string_view kSymbols[] = {"<->", "->", "<=", "{", "}", "(", ")",
                                                            "!",   "&",  "|",  ",", ":", ";"};
            const auto* match = std::ranges::find_if(
                kSymbols, [&](std::string_view s) { return source.substr(i, s.size()) == s; });
            if (match == std::end(kSymbols)) {
                throw ParseError(std::string("unexpected character '") + c + "'", line, column);
            }
            out.push_back({Token::Symbol, std::string(*match), line, column});
            i += match->size();
        }
    }
    out.push_back({Token::End, "end of file", line, i - line_start + 1});
    return out;
}

[[nodiscard]] std::size_t edit_distance(std::string_view a, std::string_view b) {
    std::vector<std::size_t> row(b.size() + 1);
    for (std::size_t j = 0; j <= b.size(); ++j) row[j] = j;
    for (std::size_t i = 1; i <= a.size(); ++i) {
        std::size_t diagonal = row[0];
        row[0] = i;
        for (std::size_t j = 1; j <= b.size(); ++j) {
            const std::size_t change = diagonal + (a[i - 1] == b[j - 1] ? 0U : 1U);
            diagonal = row[j];
            row[j] = std::min({row[j] + 1, row[j - 1] + 1, change});
        }
    }
    return row.back();
}

[[nodiscard]] std::string unknown_option(const Rulebook& book, std::string_view code) {
    std::string message = "no option is called " + std::string(code);
    const Option* best = nullptr;
    std::size_t best_distance = 3;  // further away than this is not a typing slip
    for (const Option& o : book.options) {
        const std::size_t d = edit_distance(code, o.code);
        if (d < best_distance) {
            best_distance = d;
            best = &o;
        }
    }
    if (best != nullptr) message += "; did you mean " + best->code + "?";
    return message;
}

class Parser {
  public:
    explicit Parser(std::string_view source) : tokens_(tokenise(source)) {}

    [[nodiscard]] Rulebook run() {
        expect_word("rulebook");
        book_.title = expect(Token::Text, "the rulebook's title in quotes").text;
        while (peek().kind != Token::End) {
            if (accept_word("family")) {
                family();
            } else if (accept_word("rule")) {
                rule();
            } else {
                fail("expected 'family' or 'rule', found '" + peek().text + "'");
            }
        }
        return std::move(book_);
    }

  private:
    [[nodiscard]] const Lexeme& peek() const { return tokens_[at_]; }
    const Lexeme& next() { return tokens_[at_ + 1 < tokens_.size() ? at_++ : at_]; }
    [[noreturn]] void fail(const std::string& message) const { fail(message, peek()); }
    [[noreturn]] static void fail(const std::string& message, const Lexeme& at) {
        throw ParseError(message, at.line, at.column);
    }
    [[nodiscard]] bool accept(std::string_view symbol) {
        if (peek().kind != Token::Symbol || peek().text != symbol) return false;
        next();
        return true;
    }
    [[nodiscard]] bool accept_word(std::string_view word) {
        if (peek().kind != Token::Word || peek().text != word) return false;
        next();
        return true;
    }
    void expect_symbol(std::string_view symbol) {
        if (!accept(symbol)) {
            fail("expected '" + std::string(symbol) + "', found '" + peek().text + "'");
        }
    }
    void expect_word(std::string_view word) {
        if (!accept_word(word)) {
            fail("expected '" + std::string(word) + "', found '" + peek().text + "'");
        }
    }
    const Lexeme& expect(Token kind, const std::string& what) {
        if (peek().kind != kind) fail("expected " + what + ", found '" + peek().text + "'");
        return next();
    }
    [[nodiscard]] std::int64_t number() {
        const Lexeme& t = expect(Token::Word, "a whole number");
        std::int64_t value = 0;
        const char* end = t.text.data() + t.text.size();
        const auto [stop, error] = std::from_chars(t.text.data(), end, value);
        if (error != std::errc{} || stop != end || value > 1'000'000) {
            fail("expected a whole number up to 1000000, found '" + t.text + "'", t);
        }
        return value;
    }
    [[nodiscard]] Date date() {
        const Lexeme& t = expect(Token::Word, "a date");
        const auto value = parse_date(t.text);
        if (!value) fail("expected a date like 2027-03-01, found '" + t.text + "'", t);
        return *value;
    }

    void family() {
        const Lexeme& code = expect(Token::Word, "a family code");
        if (!family_codes_.insert(code.text).second) {
            fail("family " + code.text + " is defined twice", code);
        }
        const std::string name = expect(Token::Text, "the family's name in quotes").text;
        Choice choice = Choice::One;
        if (accept_word("optional")) {
            choice = Choice::Optional;
        } else if (accept_word("any")) {
            choice = Choice::Any;
        } else if (!accept_word("one")) {
            fail("expected 'one', 'optional' or 'any', found '" + peek().text + "'");
        }
        const FamilyId id = book_.add_family(code.text, name, choice);
        expect_symbol("{");
        while (!accept("}")) {
            const Lexeme& option = expect(Token::Word, "an option code or '}'");
            if (option.text == "mass" || option.text == "atmost") {
                fail("'" + option.text + "' has a meaning in rules, so it cannot name an option",
                     option);
            }
            if (book_.find_option(option.text)) {
                fail("option " + option.text + " is defined twice", option);
            }
            const std::string label = expect(Token::Text, "the option's name in quotes").text;
            std::int64_t mass = 0;
            std::int64_t price = 0;
            while (true) {
                if (accept_word("mass")) {
                    mass = number();
                } else if (accept_word("price")) {
                    price = number();
                } else {
                    break;
                }
            }
            book_.add_option(id, option.text, label, mass, price);
        }
        if (book_.families[id].options.empty())
            fail("family " + code.text + " has no options", code);
    }

    void rule() {
        Rule r;
        const Lexeme& code = expect(Token::Word, "a rule code");
        if (!rule_codes_.insert(code.text).second)
            fail("rule " + code.text + " is defined twice", code);
        r.code = code.text;
        r.reason = expect(Token::Text, "the reason for the rule in quotes").text;
        expect_symbol(":");
        r.condition = iff();
        if (accept_word("from")) r.from = date();
        if (accept_word("until")) r.until = date();
        if (r.from && r.until && *r.until < *r.from) {
            fail("rule " + r.code + " ends before it starts", code);
        }
        expect_symbol(";");
        book_.rules.push_back(std::move(r));
    }

    // Loosest first: <->, then -> (to the right), then |, then &, then !.
    [[nodiscard]] ExprPtr iff() {
        ExprPtr left = implies();
        while (accept("<->")) left = Expr::combine(Expr::Kind::Iff, {left, implies()});
        return left;
    }
    [[nodiscard]] ExprPtr implies() {
        ExprPtr left = either();
        if (accept("->")) return Expr::combine(Expr::Kind::Implies, {left, implies()});
        return left;
    }
    [[nodiscard]] ExprPtr either() {
        std::vector<ExprPtr> parts{both()};
        while (accept("|")) parts.push_back(both());
        return parts.size() == 1 ? parts[0] : Expr::combine(Expr::Kind::Or, std::move(parts));
    }
    [[nodiscard]] ExprPtr both() {
        std::vector<ExprPtr> parts{unary()};
        while (accept("&")) parts.push_back(unary());
        return parts.size() == 1 ? parts[0] : Expr::combine(Expr::Kind::And, std::move(parts));
    }
    [[nodiscard]] ExprPtr unary() {
        if (++depth_ > kMaxDepth) fail("this rule is nested too deeply");
        ExprPtr result;
        if (accept("!")) {
            result = Expr::negate(unary());
        } else if (accept("(")) {
            result = iff();
            expect_symbol(")");
        } else if (accept_word("atmost")) {
            const std::int64_t limit = number();
            expect_symbol("(");
            std::vector<ExprPtr> parts{iff()};
            while (accept(",")) parts.push_back(iff());
            expect_symbol(")");
            result = Expr::at_most(limit, std::move(parts));
        } else if (accept_word("mass")) {
            expect_symbol("<=");
            result = Expr::mass_at_most(number());
        } else {
            const Lexeme& t = expect(Token::Word, "an option code");
            const auto id = book_.find_option(t.text);
            if (!id) fail(unknown_option(book_, t.text), t);
            result = Expr::pick(*id);
        }
        --depth_;
        return result;
    }

    static constexpr int kMaxDepth = 200;
    std::vector<Lexeme> tokens_;
    std::size_t at_ = 0;
    int depth_ = 0;
    Rulebook book_;
    std::unordered_set<std::string> family_codes_;
    std::unordered_set<std::string> rule_codes_;
};

}  // namespace

Rulebook parse_rulebook(std::string_view text) { return Parser(text).run(); }

Rulebook load_rulebook(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open " + path);
    std::ostringstream text;
    text << in.rdbuf();
    return parse_rulebook(text.str());
}

Selection parse_selection(const Rulebook& book, std::string_view codes) {
    Selection s(book.options.size());
    std::size_t i = 0;
    while (i < codes.size()) {
        const std::size_t end = std::min(codes.find_first_of(", \t\r\n", i), codes.size());
        if (end > i) {
            const std::string_view code = codes.substr(i, end - i);
            const auto id = book.find_option(code);
            if (!id) throw std::invalid_argument(unknown_option(book, code));
            s.set(*id);
        }
        i = end + 1;
    }
    return s;
}

}  // namespace buildbook
