#include "disclosure/load_file.hpp"

#include <gtest/gtest.h>

#include <sstream>

#include "disclosure/generator.hpp"
#include "support.hpp"

namespace disclosure {
namespace {

std::string record(const std::vector<std::string>& values) {
    std::string out;
    for (const auto& v : values) {
        if (!out.empty()) out += '\x14';
        out += "\xC3\xBE" + v + "\xC3\xBE";
    }
    return out + "\n";
}

const std::vector<std::string> kHeader{"DOCID",   "CUSTODIAN", "FROM",   "TO",  "SUBJECT",
                                       "SENTUTC", "ATTACH",    "CODING", "TEXT"};
const std::vector<std::string> kGood{
    "D1", "Moira", "a@x", "b@x; c@x", "Wall", "2026-01-15T10:02:00Z", "", "", "Hello\xC2\xAEthere"};

Corpus read(const std::string& text) {
    std::istringstream in(text);
    return read_load_file(in);
}

std::string complaint(const std::string& text) {
    try {
        (void)read(text);
    } catch (const LoadFileError& e) {
        return e.what();
    }
    return "accepted";
}

TEST(LoadFileTest, ReadsARecord) {
    const auto corpus = read("\xEF\xBB\xBF" + record(kHeader) + record(kGood));
    ASSERT_EQ(corpus.size(), 1U);
    EXPECT_EQ(corpus[0].body, "Hello\nthere");
    EXPECT_EQ(corpus[0].to, (std::vector<std::string>{"b@x", "c@x"}));
}

TEST(LoadFileTest, ColumnsMayComeInAnyOrder) {
    auto header = kHeader;
    auto values = kGood;
    std::swap(header[0], header[8]);
    std::swap(values[0], values[8]);
    EXPECT_EQ(read(record(header) + record(values))[0].id, "D1");
}

TEST(LoadFileTest, AGeneratedCollectionRoundTrips) {
    const auto made = generate_corpus(400, 3).documents;
    std::stringstream file;
    write_load_file(file, made);
    const auto back = read_load_file(file);
    ASSERT_EQ(back.size(), made.size());
    for (std::size_t i = 0; i < made.size(); ++i) {
        EXPECT_EQ(back[i].id, made[i].id);
        EXPECT_EQ(back[i].body, made[i].body);
        EXPECT_EQ(back[i].sent, made[i].sent);
        EXPECT_EQ(back[i].attachments, made[i].attachments);
        EXPECT_EQ(back[i].coding, made[i].coding);
    }
}

struct BadCase {
    const char* name;
    std::size_t column;
    std::string value;
    std::string complaint;
};
class BadRecordTest : public ::testing::TestWithParam<BadCase> {};
TEST_P(BadRecordTest, IsRefusedWithItsLine) {
    auto values = kGood;
    values[GetParam().column] = GetParam().value;
    EXPECT_EQ(complaint(record(kHeader) + record(values)), "line 2: " + GetParam().complaint);
}
INSTANTIATE_TEST_SUITE_P(Cases, BadRecordTest,
                         ::testing::Values(BadCase{"NoNumber", 0, "", "no document number"},
                                           BadCase{"BadDate", 5, "15/01/2026",
                                                   "the sent date is not a UTC date and time"},
                                           BadCase{"BadCoding", 7, "maybe",
                                                   "unknown coding 'maybe'"}),
                         [](const auto& param) { return param.param.name; });

TEST(LoadFileTest, RefusesAFileItCannotTrust) {
    EXPECT_EQ(complaint(""), "the file is empty");
    EXPECT_EQ(complaint(record({"DOCID"})), "line 1: no column called CUSTODIAN");
    EXPECT_EQ(complaint(record(kHeader) + record(kGood) + record(kGood)),
              "line 3: document number D1 is repeated");
    EXPECT_EQ(complaint(record(kHeader) + record({"D1", "x"})),
              "line 2: expected 9 values, found 2");
    EXPECT_EQ(complaint(record(kHeader) + "\xC3\xBE"
                                          "D1"),
              "line 2: a value is not closed");
    EXPECT_EQ(complaint(record(kHeader) + "D1"), "line 2: a value does not start with a thorn");
}

TEST(LoadFileTest, WillNotWriteAValueThatWouldBreakTheFile) {
    std::ostringstream out;
    EXPECT_THROW(write_rows(out, {{"a\x14 b"}}), LoadFileError);
    EXPECT_THROW(write_rows(out, {{"\xC3\xBE"}}), LoadFileError);
}

}  // namespace
}  // namespace disclosure
