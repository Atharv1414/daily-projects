#include <algorithm>
#include <array>
#include <cctype>

#include "cdrq/sql.hpp"

namespace cdrq {

namespace {

constexpr std::array<std::string_view, 27> kKeywords{
    "SELECT", "FROM", "WHERE", "GROUP",    "BY",      "ORDER",   "ASC",  "DESC",  "LIMIT",
    "AND",    "OR",   "NOT",   "IN",       "IS",      "NULL",    "AS",   "COUNT", "SUM",
    "AVG",    "MIN",  "MAX",   "DISTINCT", "BETWEEN", "EXPLAIN", "HOUR", "DATE",  "WEEKDAY"};

bool is_ident_start(char c) { return std::isalpha(static_cast<unsigned char>(c)) != 0 || c == '_'; }
bool is_ident_char(char c) { return std::isalnum(static_cast<unsigned char>(c)) != 0 || c == '_'; }
bool is_digit(char c) { return c >= '0' && c <= '9'; }

}  // namespace

std::vector<Token> tokenize(std::string_view sql) {
    std::vector<Token> tokens;
    std::size_t i = 0;
    while (i < sql.size()) {
        const char c = sql[i];
        if (std::isspace(static_cast<unsigned char>(c)) != 0) {
            ++i;
            continue;
        }
        if (c == '-' && i + 1 < sql.size() && sql[i + 1] == '-') {  // line comment
            while (i < sql.size() && sql[i] != '\n') {
                ++i;
            }
            continue;
        }
        const std::size_t start = i;
        if (is_ident_start(c)) {
            while (i < sql.size() && is_ident_char(sql[i])) {
                ++i;
            }
            std::string word(sql.substr(start, i - start));
            std::string upper = word;
            std::transform(upper.begin(), upper.end(), upper.begin(),
                           [](unsigned char ch) { return static_cast<char>(std::toupper(ch)); });
            const bool kw = std::find(kKeywords.begin(), kKeywords.end(), upper) != kKeywords.end();
            tokens.push_back(
                {kw ? TokenKind::Keyword : TokenKind::Identifier, kw ? upper : word, start});
            continue;
        }
        const bool negative_number = c == '-' && i + 1 < sql.size() && is_digit(sql[i + 1]) &&
                                     (tokens.empty() || tokens.back().kind == TokenKind::Symbol ||
                                      tokens.back().kind == TokenKind::Keyword);
        if (is_digit(c) || negative_number) {
            ++i;
            bool decimal = false;
            while (i < sql.size() && (is_digit(sql[i]) || (sql[i] == '.' && !decimal))) {
                decimal = decimal || sql[i] == '.';
                ++i;
            }
            tokens.push_back({decimal ? TokenKind::Decimal : TokenKind::Integer,
                              std::string(sql.substr(start, i - start)), start});
            continue;
        }
        if (c == '\'') {
            std::string text;
            ++i;
            while (true) {
                if (i >= sql.size()) {
                    throw QueryError("unterminated string literal", start);
                }
                if (sql[i] == '\'') {
                    if (i + 1 < sql.size() && sql[i + 1] == '\'') {
                        text.push_back('\'');
                        i += 2;
                        continue;
                    }
                    ++i;
                    break;
                }
                text.push_back(sql[i++]);
            }
            tokens.push_back({TokenKind::String, std::move(text), start});
            continue;
        }
        if (c == '"') {  // quoted identifier
            const std::size_t close = sql.find('"', i + 1);
            if (close == std::string_view::npos) {
                throw QueryError("unterminated quoted identifier", start);
            }
            tokens.push_back(
                {TokenKind::Identifier, std::string(sql.substr(i + 1, close - i - 1)), start});
            i = close + 1;
            continue;
        }
        const std::string_view two = sql.substr(i, 2);
        if (two == "<=" || two == ">=" || two == "<>" || two == "!=") {
            tokens.push_back({TokenKind::Symbol, std::string(two == "<>" ? "!=" : two), start});
            i += 2;
            continue;
        }
        if (std::string_view("(),*=<>;").find(c) != std::string_view::npos) {
            tokens.push_back({TokenKind::Symbol, std::string(1, c), start});
            ++i;
            continue;
        }
        throw QueryError(std::string("unexpected character '") + c + "'", start);
    }
    tokens.push_back({TokenKind::End, "", sql.size()});
    return tokens;
}

}  // namespace cdrq
