#include "dwyu/cc/private/program_options.h"
#include "dwyu/cc/private/utils.h"

#include <nlohmann/json.hpp>

#include <exception>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace dwyu {
namespace {

struct ProgramOptions {
    std::string report{};
    std::string output{};
    std::vector<std::string> headers{};
};

ProgramOptions parseProgramOptions(int argc, ProgramOptionsParser::ConstCharArray argv) {
    ProgramOptions options{};
    ProgramOptionsParser parser{};

    // DWYU analysis report of a target
    parser.addOptionValue("--report", options.report);
    // File with the computed fixes
    parser.addOptionValue("--output", options.output);
    // JSON encoded [header, dependency] pairs. The dependency is empty if no provider was found.
    parser.addOptionList("--headers", options.headers);

    parser.parseOptions(argc, argv);

    return options;
}

std::set<std::string> collectIncludes(const nlohmann::json& includes_by_file) {
    std::set<std::string> result{};
    for (const auto& file_and_includes : includes_by_file.items()) {
        for (const auto& include : file_and_includes.value()) {
            result.insert(include.get<std::string>());
        }
    }
    return result;
}

std::string dependencyForHeader(const std::map<std::string, std::string>& dependencies, const std::string& header) {
    auto found = dependencies.find(header);
    if (found != dependencies.end()) {
        return found->second;
    }

    // Tree artifacts are represented by their directory path followed by a slash.
    // Search from the innermost directory outward to find the most specific matching tree.
    auto slash = header.rfind('/');
    while (slash != std::string::npos) {
        found = dependencies.find(header.substr(0, slash + 1));
        if (found != dependencies.end()) {
            return found->second;
        }
        if (slash == 0) {
            break;
        }
        slash = header.rfind('/', slash - 1);
    }
    return {};
}

std::set<std::string> dependenciesForIncludes(const nlohmann::json& includes_by_file,
                                              const std::map<std::string, std::string>& dependencies) {
    const auto headers = collectIncludes(includes_by_file);
    std::set<std::string> result{};
    for (const auto& header : headers) {
        const auto dependency = dependencyForHeader(dependencies, header);
        if (!dependency.empty()) {
            result.insert(dependency);
        }
    }
    return result;
}

int main_impl(const ProgramOptions& options) {
    std::ifstream report_file{options.report};
    if (!report_file.is_open()) {
        dwyu::abortWithError("Unable to open report file '", options.report, "'");
    }
    const auto report = nlohmann::json::parse(report_file);
    const auto target = report.at("analyzed_target").get<std::string>();

    std::map<std::string, std::string> dependency_by_header{};
    for (const auto& entry : options.headers) {
        const auto pair = nlohmann::json::parse(entry);
        dependency_by_header[pair.at(0).get<std::string>()] = pair.at(1).get<std::string>();
    }

    auto additions = dependenciesForIncludes(report.at("public_includes_without_dep"), dependency_by_header);
    auto private_additions = dependenciesForIncludes(report.at("private_includes_without_dep"), dependency_by_header);
    if (report.at("use_implementation_deps").get<bool>()) {
        for (const auto& dependency : additions) {
            private_additions.erase(dependency);
        }
    }
    else {
        additions.insert(private_additions.begin(), private_additions.end());
        private_additions.clear();
    }

    const auto private_deps = report.at("deps_which_should_be_private").get<std::set<std::string>>();
    private_additions.insert(private_deps.begin(), private_deps.end());
    auto deps_to_remove = report.at("unused_deps").get<std::set<std::string>>();
    deps_to_remove.insert(private_deps.begin(), private_deps.end());

    const nlohmann::json fixes = {
        {"target", target},
        {"add", {{"deps", additions}, {"implementation_deps", private_additions}}},
        {"remove", {{"deps", deps_to_remove}, {"implementation_deps", report.at("unused_implementation_deps")}}},
    };

    std::ofstream output{options.output};
    output << fixes.dump(2) << "\n";
    output.close();
    if (!output) {
        dwyu::abortWithError("Unable to write output file '", options.output, "'");
    }

    return 0;
}

} // namespace
} // namespace dwyu

int main(int argc, char* argv[]) {
    try {
        return dwyu::main_impl(dwyu::parseProgramOptions(argc, argv));
    } catch (const std::exception& exception) {
        dwyu::abortWithError("Aborting due to exception: ", exception.what());
    } catch (...) {
        dwyu::abortWithError("Aborting due to an unknown exception");
    }
    return 1;
}
