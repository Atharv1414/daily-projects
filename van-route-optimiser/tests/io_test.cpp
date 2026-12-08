#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>

#include "test_util.hpp"
#include "vro/construct.hpp"
#include "vro/data.hpp"

using namespace vro;

namespace {

std::filesystem::path temp_file(const std::string& name) {
    return std::filesystem::temp_directory_path() / ("vro_test_" + name);
}

}  // namespace

TEST(Io, StopsRoundTripThroughCsv) {
    GeneratorConfig cfg;
    cfg.customers = 50;
    DeliveryDay day = generate_day(cfg);
    day.customers[0].town = "Kings Sutton, \"North\"";  // needs quoting
    const auto path = temp_file("stops.csv");
    write_stops_csv(path, day);
    auto back = read_stops_csv(path);
    ASSERT_TRUE(back) << back.error().message;
    ASSERT_EQ(back.value().customers.size(), 50U);
    EXPECT_EQ(back.value().customers[0].town, day.customers[0].town);
    EXPECT_EQ(back.value().depot.id, "DEPOT");
    for (std::size_t i = 0; i < 50; ++i) {
        const Stop& a = day.customers[i];
        const Stop& b = back.value().customers[i];
        EXPECT_EQ(a.id, b.id);
        EXPECT_EQ(a.demand, b.demand);
        EXPECT_EQ(a.service, b.service);
        EXPECT_EQ(a.ready / 60, b.ready / 60);
        EXPECT_NEAR(a.loc.lat, b.loc.lat, 1e-6);
    }
    std::filesystem::remove(path);
}

TEST(Io, BadRowsAreReportedWithLineNumbers) {
    const auto path = temp_file("bad.csv");
    std::ofstream(path) << "kind,id,town,lat,lon,parcels,ready,due,service_s\n"
                        << "depot,D,Hub,52.0,-1.0,0,08:00,18:00,0\n"
                        << "customer,A,X,52.1,-1.1,two,09:00,10:00,60\n"
                        << "customer,B,X,52.1,-1.1,2,9am,10:00,60\n"
                        << "lorry,C,X,52.1,-1.1,2,09:00,10:00,60\n"
                        << "customer,D,X,52.1\n";
    auto r = read_stops_csv(path);
    ASSERT_FALSE(r);
    const std::string& msg = r.error().message;
    EXPECT_NE(msg.find("bad.csv:3: bad parcels"), std::string::npos) << msg;
    EXPECT_NE(msg.find("bad.csv:4: times must be HH:MM"), std::string::npos) << msg;
    EXPECT_NE(msg.find("bad.csv:5: kind must be"), std::string::npos) << msg;
    EXPECT_NE(msg.find("bad.csv:6: expected 9 fields"), std::string::npos) << msg;
    std::filesystem::remove(path);
}

TEST(Io, MissingColumnsAndFilesAreErrors) {
    const auto path = temp_file("cols.csv");
    std::ofstream(path) << "kind,id,lat\n";
    auto r = read_stops_csv(path);
    ASSERT_FALSE(r);
    EXPECT_NE(r.error().message.find("missing column town"), std::string::npos);
    EXPECT_FALSE(read_stops_csv(temp_file("does_not_exist.csv")));
    std::filesystem::remove(path);
}

TEST(Io, RoutesRoundTripAndCanBeCheckedIndependently) {
    const Instance inst = fixtures::generated(60);
    const Solution sol = clarke_wright(inst);
    const auto path = temp_file("routes.csv");
    write_routes_csv(path, inst, sol);
    auto back = read_routes_csv(path, inst);
    ASSERT_TRUE(back) << back.error().message;
    EXPECT_EQ(back.value().routes, sol.routes);
    EXPECT_TRUE(check_solution(inst, back.value()).empty());
    std::filesystem::remove(path);
}

TEST(Io, RoutesWithUnknownStopsOrRepeatedSequenceAreRejected) {
    const Instance inst = fixtures::generated(10);
    const auto path = temp_file("routes_bad.csv");
    std::ofstream(path) << "van,seq,stop_id\n1,1,C0001\n1,1,C0002\n";
    EXPECT_FALSE(read_routes_csv(path, inst));
    std::ofstream(path) << "van,seq,stop_id\n1,1,NOPE\n";
    auto r = read_routes_csv(path, inst);
    ASSERT_FALSE(r);
    EXPECT_NE(r.error().message.find("unknown stop NOPE"), std::string::npos);
    std::filesystem::remove(path);
}

TEST(Report, SummaryManifestAndMapDescribeThePlan) {
    const Instance inst = fixtures::generated(60);
    const Solution sol = clarke_wright(inst);
    const std::string summary = kpi_summary(inst, sol);
    EXPECT_NE(summary.find("stops served     60 of 60"), std::string::npos) << summary;
    EXPECT_NE(summary.find("£"), std::string::npos);

    const std::string manifest = van_manifest(inst, sol, 0);
    EXPECT_NE(manifest.find("Van 1:"), std::string::npos);
    EXPECT_NE(manifest.find(inst.stop(sol.routes[0][0]).id), std::string::npos);
    EXPECT_EQ(van_manifest(inst, sol, 99), "no such van\n");

    const std::string svg = render_svg(inst, sol, "Test <map>");
    std::size_t lines = 0;
    for (std::size_t p = svg.find("<polyline"); p != std::string::npos;
         p = svg.find("<polyline", p + 1)) {
        ++lines;
    }
    EXPECT_EQ(lines, sol.routes.size());
    EXPECT_NE(svg.find("Test &lt;map&gt;"), std::string::npos);
}
