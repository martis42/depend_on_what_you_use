#ifndef DWYU_CC_ASPECT_PRIVATE_PREPROCESSING_FAST_PARSING_EXTRACT_INCLUDES_H
#define DWYU_CC_ASPECT_PRIVATE_PREPROCESSING_FAST_PARSING_EXTRACT_INCLUDES_H

#include <istream>
#include <set>
#include <string>

namespace dwyu {

// From the content of a given file extract the file part of all include statements
// which are not commented out and not part of a string or character literal.
// The file part of the include statement includes the quotes or angle brackets.
std::set<std::string> extractIncludes(std::istream& stream);

} // namespace dwyu

#endif
