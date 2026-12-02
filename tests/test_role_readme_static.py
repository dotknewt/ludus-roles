from pathlib import Path
import re
import unittest

from rolelib import role_dirs, role_version

import sys

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from role_readme import (  # noqa: E402
    BEGIN,
    END,
    marker_line_indexes,
    render_block,
    replace_block,
)


def section_order_problems(readme):
    """Return level-two heading problems after the generated block."""
    problems = []
    if not readme.isascii():
        problems.append("README must contain ASCII characters only")
    begin_indexes = marker_line_indexes(readme, BEGIN)
    end_indexes = marker_line_indexes(readme, END)
    if len(begin_indexes) != 1 or len(end_indexes) != 1:
        return problems + ["README must contain exactly one generated block"]
    if begin_indexes[0] != 0:
        return problems + ["generated block must begin on line 1"]

    end_line = end_indexes[0]
    lines = readme.splitlines(keepends=True)
    trailing = "".join(lines[end_line + 1 :])
    headings = []
    in_fence = False
    fence_character = None
    fence_length = 0
    for line in trailing.splitlines():
        fence = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence = True
                fence_character = marker[0]
                fence_length = len(marker)
            elif marker[0] == fence_character and len(marker) >= fence_length:
                in_fence = False
            continue
        heading = re.match(r"^ {0,3}##[ \t]+(.+?)[ \t]*$", line)
        if not in_fence and heading:
            heading_text = re.sub(r"[ \t]+#+[ \t]*$", "", heading.group(1)).strip()
            headings.append("## " + heading_text)

    expected = {
        ("## License and attribution",),
        ("## Additional information", "## License and attribution"),
    }
    if tuple(headings) not in expected:
        problems.append(
            "headings after generated block must be optional Additional information "
            "followed by final License and attribution"
        )
    return problems


class RoleReadmeStaticTests(unittest.TestCase):
    def test_section_order_unit_cases(self):
        generated = BEGIN + "\n# role\n\n" + END + "\n"
        good = generated + "\n## Additional information\n\n## License and attribution\n"
        good_without_additional = generated + "\n## License and attribution\n"
        fenced_heading = (
            generated
            + "\n```text\n## Ignored heading\n```\n"
            + "## License and attribution\n"
        )
        cases = [
            (good, False),
            (good_without_additional, False),
            (fenced_heading, False),
            (
                generated + "\n## License and attribution\n## Additional information\n",
                True,
            ),
            (generated + "\n## Other\n## License and attribution\n", True),
            (generated, True),
        ]
        for readme, invalid in cases:
            with self.subTest(readme=readme):
                self.assertEqual(bool(section_order_problems(readme)), invalid)
        self.assertTrue(section_order_problems(good + "\nnon-ascii: \u2014"))

    def test_block_is_current(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                readme = role / "README.md"
                if not readme.is_file():
                    self.fail(f"{role.name}: README is missing")
                try:
                    expected = render_block(role, role_version(role))
                except ValueError as error:
                    self.fail(str(error))
                current = readme.read_text()
                begin_indexes = marker_line_indexes(current, BEGIN)
                end_indexes = marker_line_indexes(current, END)
                if (
                    len(begin_indexes) != 1
                    or len(end_indexes) != 1
                    or begin_indexes[0] != 0
                ):
                    self.fail(f"{role.name}: generated block markers are missing")
                replaced = replace_block(current, expected)
                if replaced != current:
                    self.fail(f"{role.name}: generated block is stale")

    def test_section_order(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                readme = role / "README.md"
                self.assertTrue(readme.is_file())
                if readme.is_file():
                    self.assertEqual(section_order_problems(readme.read_text()), [])


if __name__ == "__main__":
    unittest.main()
