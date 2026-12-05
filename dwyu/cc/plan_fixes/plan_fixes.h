#ifndef DWYU_CC_PLAN_FIXES_PLAN_FIXES_H
#define DWYU_CC_PLAN_FIXES_PLAN_FIXES_H

#include <nlohmann/json.hpp>

#include <string>
#include <vector>

namespace dwyu {

nlohmann::json createFixPlan(const nlohmann::json& report, const std::vector<std::string>& headers);

} // namespace dwyu

#endif // DWYU_CC_PLAN_FIXES_PLAN_FIXES_H
