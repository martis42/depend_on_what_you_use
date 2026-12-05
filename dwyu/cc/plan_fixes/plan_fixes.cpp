#include "dwyu/cc/plan_fixes/plan_fixes.h"

#include <nlohmann/json.hpp>

#include <map>
#include <set>
#include <string>
#include <vector>

namespace dwyu {
namespace {

std::set<std::string> collectIncludes(const nlohmann::json& includes_by_file) {
    std::set<std::string> result{};
    for (const auto& file_and_includes : includes_by_file.items()) {
        for (const auto& include : file_and_includes.value()) {
            result.insert(include.get<std::string>());
        }
    }
    return result;
}

struct HeaderProvider {
    std::string dependency;
    std::set<std::string> failed_candidates;
};

using HeaderProviders = std::map<std::string, HeaderProvider>;

struct UnresolvedHeader {
    std::set<std::string> candidates_with_failed_visibility_check;
    bool is_public_dep;
};

HeaderProviders::const_iterator providerForHeader(const HeaderProviders& dependencies, const std::string& header) {
    auto found = dependencies.find(header);
    if (found != dependencies.end()) {
        return found;
    }

    // Tree artifacts are represented by their directory path followed by a slash.
    // Search from the innermost directory outward to find the most specific matching tree.
    auto slash = header.rfind('/');
    while (slash != std::string::npos) {
        found = dependencies.find(header.substr(0, slash + 1));
        if (found != dependencies.end()) {
            return found;
        }
        if (slash == 0) {
            break;
        }
        slash = header.rfind('/', slash - 1);
    }
    return dependencies.end();
}

std::set<std::string> dependenciesForIncludes(const nlohmann::json& includes_by_file,
                                              const HeaderProviders& dependencies,
                                              std::map<std::string, UnresolvedHeader>& unresolved,
                                              const bool is_public_dep) {
    const auto headers = collectIncludes(includes_by_file);
    std::set<std::string> result{};
    for (const auto& header : headers) {
        const auto provider = providerForHeader(dependencies, header);
        if (provider != dependencies.end() && !provider->second.dependency.empty()) {
            result.insert(provider->second.dependency);
        }
        else {
            auto inserted = unresolved.emplace(header, UnresolvedHeader{provider != dependencies.end()
                                                                            ? provider->second.failed_candidates
                                                                            : std::set<std::string>{},
                                                                        is_public_dep});
            inserted.first->second.is_public_dep |= is_public_dep;
        }
    }
    return result;
}

} // namespace

nlohmann::json createFixPlan(const nlohmann::json& report, const std::vector<std::string>& headers) {
    HeaderProviders dependency_by_header{};
    for (const auto& entry : headers) {
        const auto pair = nlohmann::json::parse(entry);
        dependency_by_header[pair.at(0).get<std::string>()] = {pair.at(1).get<std::string>(),
                                                               pair.at(2).get<std::set<std::string>>()};
    }

    std::map<std::string, UnresolvedHeader> unresolved{};
    const auto use_implementation_deps = report.at("use_implementation_deps").get<bool>();
    auto additions =
        dependenciesForIncludes(report.at("public_includes_without_dep"), dependency_by_header, unresolved, true);
    auto private_additions =
        dependenciesForIncludes(report.at("private_includes_without_dep"), dependency_by_header, unresolved, false);
    if (use_implementation_deps) {
        for (const auto& dependency : additions) {
            private_additions.erase(dependency);
        }
    }
    else {
        additions.insert(private_additions.begin(), private_additions.end());
        private_additions.clear();
    }

    const auto private_deps = report.at("deps_which_should_be_private").get<std::set<std::string>>();
    auto moves = nlohmann::json::array();
    if (!private_deps.empty()) {
        moves.push_back({{"from", "deps"}, {"to", "implementation_deps"}, {"values", private_deps}});
    }

    auto unresolved_headers = nlohmann::json::array();
    for (const auto& entry : unresolved) {
        unresolved_headers.push_back(
            {{"header", entry.first},
             {"attribute", entry.second.is_public_dep || !use_implementation_deps ? "deps" : "implementation_deps"},
             {"candidates_with_failed_visibility_check", entry.second.candidates_with_failed_visibility_check}});
    }

    return {
        {"target", report.at("analyzed_target").get<std::string>()},
        {"add", {{"deps", additions}, {"implementation_deps", private_additions}}},
        {"move", moves},
        {"remove",
         {{"deps", report.at("unused_deps")}, {"implementation_deps", report.at("unused_implementation_deps")}}},
        {"unresolved_headers", unresolved_headers},
    };
}

} // namespace dwyu
