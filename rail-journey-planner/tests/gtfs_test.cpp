#include "rjp/gtfs.hpp"

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <random>

#include "rjp/csa.hpp"
#include "rjp/generator.hpp"

using namespace rjp;
namespace fs = std::filesystem;

namespace {

class TempDir {
  public:
    TempDir() {
        std::random_device rd;
        path_ = fs::temp_directory_path() / ("rjp_test_" + std::to_string(rd()));
        fs::create_directories(path_);
    }
    ~TempDir() {
        std::error_code ec;
        fs::remove_all(path_, ec);
    }
    TempDir(const TempDir&) = delete;
    TempDir& operator=(const TempDir&) = delete;
    [[nodiscard]] const fs::path& path() const { return path_; }
    void write(const std::string& name, const std::string& body) const {
        std::ofstream(path_ / name) << body;
    }

  private:
    fs::path path_;
};

void write_minimal(const TempDir& d, const std::string& stop_times) {
    d.write("stops.txt", "stop_name,stop_id\n\"Alpha, North\",AAA\nBravo,BBB\n");
    d.write("trips.txt", "trip_id\nX1\n");
    d.write("stop_times.txt",
            "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n" + stop_times);
}

}  // namespace

TEST(Csv, SplitsQuotedFields) {
    const auto r = split_csv_line(R"(a,"b,c","say ""hi""",)");
    ASSERT_TRUE(r.ok());
    ASSERT_EQ(r.value().size(), 4U);
    EXPECT_EQ(r.value()[1], "b,c");
    EXPECT_EQ(r.value()[2], "say \"hi\"");
    EXPECT_EQ(r.value()[3], "");
    EXPECT_FALSE(split_csv_line(R"(a,"open)").ok());
    EXPECT_FALSE(split_csv_line(R"(a,"x"y)").ok());
}

TEST(Gtfs, RoundTripsTheGeneratedNetwork) {
    const auto net = generate_network();
    TempDir dir;
    write_gtfs(net, dir.path());
    const auto loaded = load_gtfs(dir.path());
    ASSERT_TRUE(loaded.ok()) << loaded.error().message;
    const auto& back = loaded.value();
    EXPECT_EQ(back.station_count(), net.station_count());
    EXPECT_EQ(back.trip_count(), net.trip_count());
    EXPECT_EQ(back.connections().size(), net.connections().size());
    EXPECT_EQ(back.footpaths().size(), net.footpaths().size());
    EXPECT_EQ(back.station(*back.find_station("KGX")).min_change, minutes(15));
    ConnectionScan a(net);
    ConnectionScan b(back);
    const Query q{*net.find_station("SWA"), *net.find_station("GLQ"), hms(7, 0), 8};
    const Query q2{*back.find_station("SWA"), *back.find_station("GLQ"), hms(7, 0), 8};
    EXPECT_EQ(a.earliest_arrival(q)->arrival(), b.earliest_arrival(q2)->arrival());
}

TEST(Gtfs, OrdersCallsByStopSequenceAndReadsQuotedNames) {
    TempDir dir;
    write_minimal(dir, "X1,09:30:00,09:30:00,BBB,20\nX1,09:00:00,09:00:00,AAA,10\n");
    const auto net = load_gtfs(dir.path());
    ASSERT_TRUE(net.ok()) << net.error().message;
    EXPECT_EQ(net.value().station(0).name, "Alpha, North");
    EXPECT_EQ(net.value().trip(0).stops.front().station, 0U);
}

TEST(Gtfs, ReportsFileAndLineForBadRows) {
    TempDir dir;
    write_minimal(dir, "X1,09:00:00,09:00:00,AAA,1\nX1,9.30,09:30:00,BBB,2\n");
    const auto r = load_gtfs(dir.path());
    ASSERT_FALSE(r.ok());
    EXPECT_EQ(r.error().message, "stop_times.txt:3: bad time");

    TempDir dir2;
    write_minimal(dir2, "X1,09:00:00,09:00:00,ZZZ,1\n");
    EXPECT_EQ(load_gtfs(dir2.path()).error().message, "stop_times.txt:2: unknown stop_id ZZZ");
}

TEST(Gtfs, MissingFilesAndColumnsAreErrors) {
    TempDir dir;
    EXPECT_NE(load_gtfs(dir.path()).error().message.find("missing required file"),
              std::string::npos);
    write_minimal(dir, "X1,09:00:00,09:00:00,AAA,1\nX1,09:30:00,09:30:00,BBB,2\n");
    dir.write("transfers.txt", "from_stop_id,to_stop_id\nAAA,BBB\n");
    EXPECT_EQ(load_gtfs(dir.path()).error().message,
              "transfers.txt: missing column min_transfer_time");
}

TEST(Gtfs, TransfersSetChangeTimesAndFootpaths) {
    TempDir dir;
    write_minimal(dir, "X1,09:00:00,09:00:00,AAA,1\nX1,09:30:00,09:30:00,BBB,2\n");
    dir.write("transfers.txt",
              "from_stop_id,to_stop_id,transfer_type,min_transfer_time\r\nAAA,AAA,2,420\r\n"
              "AAA,BBB,2,900\r\n");
    const auto net = load_gtfs(dir.path());
    ASSERT_TRUE(net.ok()) << net.error().message;
    EXPECT_EQ(net.value().station(0).min_change, 420);
    ASSERT_EQ(net.value().footpaths().size(), 1U);
    EXPECT_EQ(net.value().footpaths()[0].duration, 900);
}
