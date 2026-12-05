#include "dwyu/cc/plan_fixes/plan_fixes.h"

#include <gtest/gtest.h>
#include <nlohmann/json.hpp>

#include <string>
#include <vector>

namespace dwyu {
namespace {

nlohmann::json makeReport(bool use_implementation_deps = true) {
    return {
        {"analyzed_target", "//pkg:target"},
        {"public_includes_without_dep", nlohmann::json::object()},
        {"private_includes_without_dep", nlohmann::json::object()},
        {"use_implementation_deps", use_implementation_deps},
        {"deps_which_should_be_private", nlohmann::json::array()},
        {"unused_deps", nlohmann::json::array()},
        {"unused_implementation_deps", nlohmann::json::array()},
    };
}

TEST(CreateFixPlan, SeparatesPublicAndPrivateAdditions) {
    auto report = makeReport();
    report["public_includes_without_dep"] = {{"public.h", {"public.h", "shared.h"}}};
    report["private_includes_without_dep"] = {{"private.cpp", {"private.h", "shared.h"}}};

    const auto result = createFixPlan(report, {
                                                  R"(["public.h","//:public",[]])",
                                                  R"(["private.h","//:private",[]])",
                                                  R"(["shared.h","//:shared",[]])",
                                              });

    EXPECT_EQ(result["add"]["deps"], nlohmann::json::array({"//:public", "//:shared"}));
    EXPECT_EQ(result["add"]["implementation_deps"], nlohmann::json::array({"//:private"}));
}

TEST(CreateFixPlan, AddsPrivateIncludesToDepsWhenImplementationDepsAreDisabled) {
    auto report = makeReport(false);
    report["private_includes_without_dep"] = {{"private.cpp", {"private.h"}}};

    const auto result = createFixPlan(report, {R"(["private.h","//:private",[]])"});

    EXPECT_EQ(result["add"]["deps"], nlohmann::json::array({"//:private"}));
    EXPECT_TRUE(result["add"]["implementation_deps"].empty());
}

TEST(CreateFixPlan, UsesExactAndMostSpecificTreeProviders) {
    auto report = makeReport();
    report["public_includes_without_dep"] = {
        {"consumer.cpp", {"generated/outer.h", "generated/nested/inner.h", "generated/nested/exact.h"}}};

    const auto result = createFixPlan(report, {
                                                  R"(["generated/","//:outer",[]])",
                                                  R"(["generated/nested/","//:nested",[]])",
                                                  R"(["generated/nested/exact.h","//:exact",[]])",
                                              });

    EXPECT_EQ(result["add"]["deps"], nlohmann::json::array({"//:exact", "//:nested", "//:outer"}));
}

TEST(CreateFixPlan, ReportsUnresolvedHeadersAndFailedVisibilityCandidates) {
    auto report = makeReport();
    report["public_includes_without_dep"] = {
        {"consumer.h", {"/absolute/header.h", "restricted/secret.h", "unknown.h"}}};

    const auto result = createFixPlan(report, {
                                                  R"(["restricted/","",["//:inaccessible_a","//:inaccessible_b"]])",
                                              });

    EXPECT_EQ(result["unresolved_headers"],
              nlohmann::json::array({
                  {{"header", "/absolute/header.h"},
                   {"attribute", "deps"},
                   {"candidates_with_failed_visibility_check", nlohmann::json::array()}},
                  {{"header", "restricted/secret.h"},
                   {"attribute", "deps"},
                   {"candidates_with_failed_visibility_check", {"//:inaccessible_a", "//:inaccessible_b"}}},
                  {{"header", "unknown.h"},
                   {"attribute", "deps"},
                   {"candidates_with_failed_visibility_check", nlohmann::json::array()}},
              }));
}

TEST(CreateFixPlan, RecordsAttributesForUnresolvedHeaders) {
    for (bool use_implementation_deps : {false, true}) {
        auto report = makeReport(use_implementation_deps);
        report["public_includes_without_dep"] = {{"public.h", {"public.h", "shared.h"}}};
        report["private_includes_without_dep"] = {{"private.cpp", {"private.h", "shared.h"}}};

        const auto result = createFixPlan(report, {
                                                      R"(["private.h","",["//:candidate"]])",
                                                      R"(["shared.h","",["//:candidate"]])",
                                                  });
        const auto& unresolved = result["unresolved_headers"];
        ASSERT_EQ(unresolved.size(), 3);
        EXPECT_EQ(unresolved[0]["attribute"], use_implementation_deps ? "implementation_deps" : "deps");
        EXPECT_EQ(unresolved[1]["attribute"], "deps");
        EXPECT_EQ(unresolved[2]["attribute"], "deps");
    }
}

TEST(CreateFixPlan, PreservesMovesAndRemovalsInThePlan) {
    auto report = makeReport();
    report["deps_which_should_be_private"] = {"//:move"};
    report["unused_deps"] = {"//:unused"};
    report["unused_implementation_deps"] = {"//:unused_private"};

    const auto result = createFixPlan(report, {});

    EXPECT_EQ(result["move"],
              nlohmann::json::array({{{"from", "deps"}, {"to", "implementation_deps"}, {"values", {"//:move"}}}}));
    EXPECT_EQ(result["remove"]["deps"], nlohmann::json::array({"//:unused"}));
    EXPECT_EQ(result["remove"]["implementation_deps"], nlohmann::json::array({"//:unused_private"}));
}

} // namespace
} // namespace dwyu
