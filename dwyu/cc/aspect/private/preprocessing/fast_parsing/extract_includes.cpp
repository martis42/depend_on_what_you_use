#include "dwyu/cc/aspect/private/preprocessing/fast_parsing/extract_includes.h"

#include <istream>
#include <set>
#include <string>
#include <tuple>

namespace dwyu {
namespace {

enum class ScanState { kCode, kLineComment, kBlockComment, kStringLiteral, kCharLiteral };

bool isLineBreak(const char character) {
    return character == '\n' || character == '\r';
}

bool isHorizontalWhitespace(const char character) {
    return character == ' ' || character == '\t' || character == '\f' || character == '\v';
}

// Consumes horizontal whitespace.
// Returns false if a line break or the end of the stream is reached first, without consuming it.
bool skipHorizontalWhitespace(std::istream& stream) {
    while (true) {
        const auto next = stream.peek();
        if (next == std::char_traits<char>::eof() || isLineBreak(static_cast<char>(next))) {
            return false;
        }
        if (!isHorizontalWhitespace(static_cast<char>(next))) {
            return true;
        }
        char consumed{};
        std::ignore = stream.get(consumed);
    }
}

// Reads the include directive following a '#' which starts a line.
// The header name is added to 'includes' if the directive is a well formed include statement.
// Line breaks are never consumed, so that the caller keeps track of line starts.
void extractIncludeDirective(std::istream& stream, std::set<std::string>& includes) {
    char consumed{};

    if (!skipHorizontalWhitespace(stream)) {
        return;
    }

    for (const char expected : std::string{"include"}) {
        if (stream.peek() != expected) {
            return;
        }
        std::ignore = stream.get(consumed);
    }

    if (!skipHorizontalWhitespace(stream)) {
        return;
    }

    char closing{};
    if (stream.peek() == '"') {
        closing = '"';
    }
    else if (stream.peek() == '<') {
        closing = '>';
    }
    else {
        return;
    }

    // The header name is read verbatim, comment markers inside it are no comments.
    std::ignore = stream.get(consumed);
    std::string include{};
    include += consumed;
    while (true) {
        const auto next = stream.peek();
        if (next == std::char_traits<char>::eof() || isLineBreak(static_cast<char>(next))) {
            // An unterminated header name is not a valid include statement.
            return;
        }
        std::ignore = stream.get(consumed);
        include += consumed;
        if (consumed == closing) {
            std::ignore = includes.insert(std::move(include));
            return;
        }
    }
}

} // namespace

std::set<std::string> extractIncludes(std::istream& stream) {
    std::set<std::string> includes{};

    ScanState state = ScanState::kCode;
    // A '#' starts a preprocessing directive only if nothing but whitespace and comments
    // were seen on its line so far.
    bool at_line_start = true;

    char character{};
    while (stream.get(character)) {
        switch (state) {
        case ScanState::kLineComment:
            if (isLineBreak(character)) {
                state = ScanState::kCode;
                at_line_start = true;
            }
            break;

        case ScanState::kBlockComment:
            if (character == '*' && stream.peek() == '/') {
                std::ignore = stream.get(character);
                state = ScanState::kCode;
            }
            else if (isLineBreak(character)) {
                // Newlines inside comments are retained by the translation phases,
                // thus a directive can follow the comment on the next line.
                at_line_start = true;
            }
            break;

        case ScanState::kStringLiteral:
        case ScanState::kCharLiteral: {
            const char delimiter = (state == ScanState::kStringLiteral) ? '"' : '\'';
            if (character == '\\') {
                // Skip the escaped character so that an escaped delimiter does not end the literal.
                // An escaped line break continues the literal on the next line.
                if (stream.get(character) && character == '\r' && stream.peek() == '\n') {
                    std::ignore = stream.get(character);
                }
            }
            else if (character == delimiter) {
                state = ScanState::kCode;
            }
            else if (isLineBreak(character)) {
                // A literal cannot span a line break without a line continuation.
                // Bail out on ill-formed input instead of swallowing the rest of the file.
                state = ScanState::kCode;
                at_line_start = true;
            }
            break;
        }

        case ScanState::kCode:
            if (character == '/' && stream.peek() == '/') {
                std::ignore = stream.get(character);
                state = ScanState::kLineComment;
            }
            else if (character == '/' && stream.peek() == '*') {
                std::ignore = stream.get(character);
                state = ScanState::kBlockComment;
            }
            else if (character == '"') {
                state = ScanState::kStringLiteral;
                at_line_start = false;
            }
            else if (character == '\'') {
                state = ScanState::kCharLiteral;
                at_line_start = false;
            }
            else if (character == '#' && at_line_start) {
                extractIncludeDirective(stream, includes);
                at_line_start = false;
            }
            else if (isLineBreak(character)) {
                at_line_start = true;
            }
            else if (!isHorizontalWhitespace(character)) {
                at_line_start = false;
            }
            break;
        }
    }

    return includes;
}

} // namespace dwyu
