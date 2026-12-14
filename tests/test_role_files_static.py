import ast
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import yaml

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from rolelib import (
    ROOT,
    ROLE_NAME_PATTERN,
    declared_submodules,
    galaxy_info,
    require_initialized_roles,
    repository_url,
    role_dirs,
)
from rolelib import all_role_dirs, uninitialized_roles
from pins import submodule_state

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from run_role_static_tests import run_role


def syntax_playbook_problems(playbook, role_name):
    if not isinstance(playbook, list):
        return ["syntax playbook must be a list"]

    expected_role = f"dotknewt.{role_name}"
    accepted_roles = (expected_role, "{{ playbook_dir | dirname }}")
    for play in playbook:
        if not isinstance(play, dict):
            continue
        roles = play.get("roles")
        if not isinstance(roles, list):
            continue
        for entry in roles:
            if entry in accepted_roles:
                return []
            if (
                isinstance(entry, dict)
                and entry.get("role", entry.get("name")) in accepted_roles
            ):
                return []
    return [f"no play applies {expected_role}"]


def static_test_argv_problems(source):
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"does not parse: {error}"]

    argv_accesses = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr == "argv"
        and isinstance(node.value, ast.Name)
        and node.value.id == "sys"
    ]
    guarded_accesses = set()
    for statement in tree.body:
        if not isinstance(statement, ast.If):
            continue
        test = statement.test
        if not (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == "__main__"
        ):
            continue
        for body_statement in statement.body:
            guarded_accesses.update(id(node) for node in ast.walk(body_statement))
    if all(id(node) in guarded_accesses for node in argv_accesses):
        return []
    return ["sys.argv must only be used inside a top-level __main__ guard"]


class RoleFileRuleUnitTests(unittest.TestCase):
    def test_syntax_playbook_rule_accepts_string_and_mapping_roles(self):
        self.assertEqual(
            syntax_playbook_problems([{"roles": ["dotknewt.example"]}], "example"),
            [],
        )
        self.assertEqual(
            syntax_playbook_problems(
                [{"roles": [{"name": "dotknewt.example"}]}], "example"
            ),
            [],
        )
        self.assertEqual(
            syntax_playbook_problems(
                [{"roles": [{"role": "dotknewt.example"}]}], "example"
            ),
            [],
        )

    def test_syntax_playbook_rule_accepts_checkout_path_string_and_mappings(self):
        checkout_role = "{{ playbook_dir | dirname }}"
        for entry in (
            checkout_role,
            {"name": checkout_role},
            {"role": checkout_role},
        ):
            with self.subTest(entry=entry):
                self.assertEqual(
                    syntax_playbook_problems([{"roles": [entry]}], "example"),
                    [],
                )

    def test_syntax_playbook_rule_rejects_missing_role(self):
        invalid_entries = (
            "dotknewt.other",
            "..",
            "../example",
            "/tmp/example",
            "{{ playbook_dir }}",
            "{{ playbook_dir | basename }}",
            {"name": "dotknewt.other"},
            {"role": ".."},
            {"name": "{{ playbook_dir }}"},
            {"role": "..", "name": "{{ playbook_dir | dirname }}"},
        )
        for entry in invalid_entries:
            with self.subTest(entry=entry):
                problems = syntax_playbook_problems(
                    [{"roles": [entry]}],
                    "example",
                )
                self.assertEqual(problems, ["no play applies dotknewt.example"])

    def test_static_test_rule_checks_only_main_guarded_argv(self):
        cases = [
            (
                "import sys\nvalue = sys.argv[1]\n",
                ["sys.argv must only be used inside a top-level __main__ guard"],
            ),
            (
                "import sys\n"
                "def read_argument():\n"
                "    return sys.argv[1]\n"
                "read_argument()\n",
                ["sys.argv must only be used inside a top-level __main__ guard"],
            ),
            (
                "import sys\n"
                "def read_argument(arguments):\n"
                "    return arguments[0]\n"
                'if __name__ == "__main__":\n'
                "    value = read_argument(sys.argv[1:])\n",
                [],
            ),
            (
                "import sys\nif __name__ == sys.argv[1]:\n    pass\n",
                ["sys.argv must only be used inside a top-level __main__ guard"],
            ),
            (
                "import sys\nARGS = sys.argv[1:] if __name__ == '__main__' else []\n",
                ["sys.argv must only be used inside a top-level __main__ guard"],
            ),
            ("import sys\nprint('no arguments')\n", []),
            ("if this is not valid Python:\n", ["does not parse:"]),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                problems = static_test_argv_problems(source)
                if expected == ["does not parse:"]:
                    self.assertEqual(len(problems), 1)
                    self.assertTrue(problems[0].startswith(expected[0]))
                else:
                    self.assertEqual(problems, expected)

    def test_post_split_skip_reasons_distinguish_vendored_and_uninitialized(self):
        test_globals = RoleFileStaticTests._require_initialized_submodules.__globals__
        require_globals = require_initialized_roles.__globals__
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "ansible" / "roles").mkdir(parents=True)
            with (
                mock.patch.dict(test_globals, {"ROOT": root}),
                mock.patch.dict(require_globals, {"ROOT": root}),
            ):
                with self.assertRaisesRegex(
                    unittest.SkipTest,
                    "roles are vendored directories, not submodules",
                ):
                    RoleFileStaticTests._require_initialized_submodules()

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "ansible" / "roles").mkdir(parents=True)
            (root / ".gitmodules").write_text(
                '[submodule "example"]\n'
                "\tpath = ansible/roles/example\n"
                "\turl = https://example.invalid/example\n"
            )
            with (
                mock.patch.dict(test_globals, {"ROOT": root}),
                mock.patch.dict(require_globals, {"ROOT": root}),
            ):
                with self.assertRaisesRegex(
                    unittest.SkipTest,
                    "Role submodules are not checked out. Run: "
                    "git submodule update --init --recursive",
                ):
                    RoleFileStaticTests._require_initialized_submodules()


class RoleFileStaticTests(unittest.TestCase):
    def test_submodules_initialized(self):
        roles = uninitialized_roles()
        if roles:
            self.fail(
                "Role submodules are not checked out. Run: git submodule update "
                f"--init --recursive\nUninitialized roles: {', '.join(roles)}"
            )

    def test_gitmodules(self):
        self._require_initialized_submodules()
        declared = declared_submodules(ROOT)
        state = submodule_state(ROOT)
        self.assertEqual(
            set(declared),
            {f"ansible/roles/{role.name}" for role in all_role_dirs()},
        )
        for role in all_role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(state.get(role.name), "ok")
                self.assertEqual(
                    declared[f"ansible/roles/{role.name}"],
                    repository_url(role.name),
                )
                self.assertRegex(role.name, ROLE_NAME_PATTERN)

    def test_role_repository_files(self):
        self._require_initialized_submodules()
        for role in all_role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    (role / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes()
                )
                standard = (ROOT / "docs" / "role-standard.md").read_text()
                match = re.search(
                    r"Each role repository has the AGPL `LICENSE` and this "
                    r"`\.gitignore`:\n\n```gitignore\n(.*?)```",
                    standard,
                    re.DOTALL,
                )
                self.assertIsNotNone(
                    match,
                    "required .gitignore block not found in docs/role-standard.md",
                )
                required = match.group(1)
                actual = (role / ".gitignore").read_text()
                self.assertTrue(
                    actual.startswith(required),
                    f"{role}: .gitignore does not start with the required standard block",
                )

    def test_syntax_playbook_exists(self):
        for role in role_dirs():
            path = role / "tests" / "syntax.yml"
            with self.subTest(role=role.name):
                self.assertTrue(path.is_file(), f"{path} does not exist")
                playbook = yaml.safe_load(path.read_text())
                problems = syntax_playbook_problems(
                    playbook, galaxy_info(role)["role_name"]
                )
                self.assertEqual(problems, [], "; ".join(problems))

    def test_static_tests_are_discoverable(self):
        for role in role_dirs():
            for path in sorted((role / "tests").glob("test_*static.py")):
                with self.subTest(role=role.name, path=path):
                    self.assertTrue(
                        not static_test_argv_problems(path.read_text()),
                        f"{path}: "
                        + "; ".join(static_test_argv_problems(path.read_text())),
                    )

    def test_runner_handles_passing_failing_empty_and_renamed_roles(self):
        script = TOOLS / "run_role_static_tests.py"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            passing = self._make_role(
                root / "passing-directory", "passing_role", "pass"
            )
            failing = self._make_role(
                root / "failing-directory", "failing_role", "fail"
            )
            empty = self._make_role(root / "empty-directory", "empty_role", None)
            renamed = self._make_role(root / "directory-name", "metadata_role", "pass")
            invalid = root / "invalid-directory"
            invalid.mkdir()
            role_name, status, _output = run_role(passing)
            self.assertEqual((role_name, status), ("passing_role", "PASS"))
            role_name, status, _output = run_role(empty)
            self.assertEqual((role_name, status), ("empty_role", "NONE"))
            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    str(passing),
                    str(failing),
                    str(empty),
                    str(renamed),
                ],
                text=True,
                capture_output=True,
                check=False,
                env=self._runner_environment(),
            )
            for role in (passing, failing, empty, renamed):
                self.assertFalse(list(role.rglob("__pycache__")))

            lines = result.stdout.splitlines()
            self.assertEqual(
                lines[:4],
                [
                    "PASS passing_role",
                    "FAIL failing_role",
                    "NONE empty_role",
                    "PASS metadata_role",
                ],
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAIL: test_failure", result.stdout)
            self.assertIn("--- failing_role ---", result.stdout)
            self.assertEqual(result.stderr, "")

            passing_only = subprocess.run(
                [sys.executable, str(script), str(passing), str(empty)],
                text=True,
                capture_output=True,
                check=False,
                env=self._runner_environment(),
            )
            self.assertEqual(
                passing_only.stdout.splitlines(),
                ["PASS passing_role", "NONE empty_role"],
            )
            self.assertEqual(passing_only.returncode, 0)
            self.assertEqual(passing_only.stderr, "")

            invalid_result = subprocess.run(
                [sys.executable, str(script), str(invalid), str(passing)],
                text=True,
                capture_output=True,
                check=False,
                env=self._runner_environment(),
            )
            self.assertEqual(
                invalid_result.stdout.splitlines()[:2],
                [f"FAIL {invalid.name}", "PASS passing_role"],
            )
            self.assertIn(str(invalid / "meta" / "main.yml"), invalid_result.stdout)
            self.assertEqual(invalid_result.returncode, 1)
            self.assertEqual(invalid_result.stderr, "")

    @staticmethod
    def _runner_environment():
        environment = dict(os.environ)
        environment.pop("PYTHONDONTWRITEBYTECODE", None)
        return environment

    @staticmethod
    def _make_role(root, role_name, test_kind):
        (root / "meta").mkdir(parents=True)
        (root / "tests").mkdir()
        (root / "meta" / "main.yml").write_text(
            yaml.safe_dump({"galaxy_info": {"role_name": role_name}})
        )
        if test_kind == "pass":
            source = (
                "import unittest\n\n"
                "class StaticTests(unittest.TestCase):\n"
                "    def test_pass(self):\n"
                "        pass\n"
            )
            (root / "tests" / "test_pass_static.py").write_text(source)
        elif test_kind == "fail":
            source = (
                "import unittest\n\n"
                "class StaticTests(unittest.TestCase):\n"
                "    def test_failure(self):\n"
                "        self.fail('expected failure')\n"
            )
            (root / "tests" / "test_failure_static.py").write_text(source)
        return root

    @staticmethod
    def _require_initialized_submodules():
        require_initialized_roles()
        if not any(value == "ok" for value in submodule_state(ROOT).values()):
            raise unittest.SkipTest("roles are vendored directories, not submodules")


if __name__ == "__main__":
    unittest.main()
