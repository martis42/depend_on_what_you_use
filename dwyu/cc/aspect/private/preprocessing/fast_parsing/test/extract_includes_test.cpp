#include "dwyu/cc/aspect/private/preprocessing/fast_parsing/extract_includes.h"

#include <fstream>
#include <gtest/gtest.h>
#include <set>
#include <sstream>
#include <string>

namespace dwyu {
namespace {

TEST(extractIncludes, EmptyResultForEmptyInput) {
    std::istringstream test_input{std::string{""}};

    const auto result = extractIncludes(test_input);

    EXPECT_TRUE(result.empty());
}

TEST(extractIncludes, EmptyResultForNoIncludes) {
    std::stringstream text{};
    text << "Some unrelated" << "\n";
    text << "stuff here" << "\n";

    const auto result = extractIncludes(text);

    EXPECT_TRUE(result.empty());
}

TEST(extractIncludes, ExtractIncludes) {
    std::stringstream text{};
    text << "#include \"foo.h\"" << "\n";
    text << "  #include<some/path.h>" << "\n";
    text << "#include     <no_extension>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"\"foo.h\"", "<some/path.h>", "<no_extension>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreUnrelatedPreprocessorStatements) {
    std::stringstream text{};
    text << "#ifdef \"foo.h\"" << "\n";
    text << "#incclude \"bar.h\"" << "\n";

    const auto result = extractIncludes(text);

    EXPECT_TRUE(result.empty());
}

TEST(extractIncludes, IgnoreIllFormedIncludeStatement) {
    std::stringstream text{};
    text << "#includeInvalid" << "\n";

    const auto result = extractIncludes(text);

    EXPECT_TRUE(result.empty());
}

TEST(extractIncludes, IgnoreCommentedLines) {
    std::stringstream text{};
    text << "// #include <foo.h>" << "\n";
    text << "#include <riff.h>" << "\n";
    text << "//#include \"bar.h\"" << "\r";
    text << "#include <raff.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected{"<raff.h>", "<riff.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreCStyleComments) {
    std::stringstream text{};
    text << "/*\n";
    text << "#include <foo.h>" << "\n";
    text << "#include \"bar.h\"" << "\n";
    text << "*\\\n";

    const auto result = extractIncludes(text);

    EXPECT_TRUE(result.empty());
}

TEST(extractIncludes, IgnoreCommentAfterRealInclude) {
    std::stringstream text{};
    text << "#include <foo.h> // #include <bar.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<foo.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreCStyleCommentsInLineWithRealInclude) {
    std::stringstream text{};
    text << "/*#include <foo.h>*/ #include <bar.h> /*#include <foobar.h>*/" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<bar.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, CloseCStyleCommentNoMatterHowOftenOpened) {
    std::stringstream text{};
    text << "/* /* /* #include <foo.h>*/ #include <bar.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<bar.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreCStyleCommentOpenendInCommentedLine) {
    std::stringstream text{};
    text << "// /*" << "\n";
    text << "#include <foo.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<foo.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, ExtractIncludeWithWhitespaceAfterHash) {
    std::stringstream text{};
    text << "#  include <a.h>" << "\n";
    text << "# include \"b.h\"" << "\n";
    text << "#\tinclude<c.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<a.h>", "\"b.h\"", "<c.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, ExtractIncludeWithWhitespaceBeforeHeader) {
    std::stringstream text{};
    text << "#include\t\"a.h\"" << "\n";
    text << "#include \t <b.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"\"a.h\"", "<b.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, ExtractIncludePathContainingCommentMarkers) {
    std::stringstream text{};
    text << "#include \"a//b.h\"" << "\n";
    text << "#include <c/*d.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"\"a//b.h\"", "<c/*d.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreCommentOpenersInsideStringLiterals) {
    std::stringstream text{};
    text << "const char* s = \"foo/*\";" << "\n";
    text << "#include <b.h>" << "\n";
    text << "const char* t = \"a\\\" /*\";" << "\n";
    text << "#include <c.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<b.h>", "<c.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreIncludeDirectivesInsideStringLiterals) {
    std::stringstream text{};
    text << "const char* s = \"#include <x.h>\";" << "\n";
    text << "#include <y.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<y.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, IgnoreDoubleQuoteInsideCharLiteral) {
    std::stringstream text{};
    text << "const char quote = '\"';" << "\n";
    text << "#include <a.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<a.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, DigitSeparatorsDoNotHideIncludes) {
    std::stringstream text{};
    text << "const int a = 1'000;" << "\n";
    text << "const int b = 1'000'000;" << "\n";
    text << "#include <a.h>" << "\n";

    const auto result = extractIncludes(text);

    const std::set<std::string> expected = {"<a.h>"};
    EXPECT_EQ(result, expected);
}

TEST(extractIncludes, FileWithComplexCases) {
    std::ifstream instream{"dwyu/cc/aspect/private/preprocessing/fast_parsing/test/data/commented_includes.h"};
    ASSERT_TRUE(instream.is_open());

    const auto result = extractIncludes(instream);

    const std::set<std::string> expected = {
        "\"include_a.h\"", "\"include_b.h\"", "\"include_c.h\"", "<include_d.h>",
        "<include_e.h>",   "\"include_f.h\"", "\"include_g.h\"",
    };
    EXPECT_EQ(result, expected);
}

} // namespace
} // namespace dwyu
