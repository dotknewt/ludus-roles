import re
import unittest

import yaml

from rolelib import (
    declared_role_requirements,
    included_role_names,
    repository_url,
    role_dirs,
    role_meta,
)


RELEASE_VERSION = re.compile(r"^release-[0-9]+$")


def included_roles_problems(included_names, declared):
    return [
        f"{name}: included role must be declared as a requirement"
        for name in sorted(included_names)
        if name.startswith("dotknewt.")
        and (name not in declared or declared[name].get("kind") != "requirement")
    ]


def declared_entries_problems(declared):
    problems = []
    for name, entry in sorted(declared.items()):
        if not name.startswith("dotknewt."):
            continue
        if entry.get("kind") != "requirement":
            problems.append(f"{name}: role must be declared as a requirement")
        role_name = name.split(".", 1)[1]
        if entry.get("src") != repository_url(role_name):
            problems.append(f"{name}: src must be {repository_url(role_name)}")
        version = entry.get("version")
        if not isinstance(version, str) or RELEASE_VERSION.fullmatch(version) is None:
            problems.append(f"{name}: version must match release-<MAJOR>")
    return problems


def unused_requirements_problems(declared, included_names):
    return [
        f"{name}: declared but never included"
        for name, entry in sorted(declared.items())
        if name.startswith("dotknewt.")
        and entry.get("kind") == "requirement"
        and name not in included_names
    ]


def requirements_file_shape_problems(entries):
    if not isinstance(entries, list):
        return ["requirements must be a list"]
    problems = []
    expected_keys = {"name", "src", "version"}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(f"entry {index}: requirement must be a mapping")
            continue
        if set(entry) != expected_keys:
            problems.append(
                f"entry {index}: requirement keys must be name, src, version"
            )
    return problems


class DependencyRuleUnitTests(unittest.TestCase):
    def test_included_roles_rule_accepts_and_rejects_data(self):
        declared = {
            "dotknewt.called": {
                "kind": "requirement",
                "src": "https://example.invalid/called",
                "version": "release-1",
            }
        }
        self.assertEqual(
            included_roles_problems({"dotknewt.called", "external.role"}, declared),
            [],
        )
        problems = included_roles_problems(
            {"dotknewt.missing", "dotknewt.dependency"},
            {
                "dotknewt.dependency": {
                    "kind": "dependency",
                    "src": None,
                    "version": None,
                }
            },
        )
        self.assertEqual(len(problems), 2)

    def test_declared_entries_rule_accepts_and_rejects_data(self):
        valid = {
            "dotknewt.linux_install_docker": {
                "kind": "requirement",
                "src": repository_url("linux_install_docker"),
                "version": "release-2",
            }
        }
        self.assertEqual(declared_entries_problems(valid), [])
        problems = declared_entries_problems(
            {
                "dotknewt.linux_install_docker": {
                    "kind": "dependency",
                    "src": "https://example.invalid/docker",
                    "version": "2.0.0",
                },
                "community.general": {
                    "kind": "requirement",
                    "src": None,
                    "version": None,
                },
            }
        )
        self.assertEqual(len(problems), 3)

    def test_unused_requirements_rule_accepts_and_rejects_data(self):
        declared = {
            "dotknewt.called": {
                "kind": "requirement",
                "src": "https://example.invalid/called",
                "version": "release-1",
            },
            "community.general": {
                "kind": "requirement",
                "src": None,
                "version": None,
            },
        }
        self.assertEqual(
            unused_requirements_problems(declared, {"dotknewt.called"}),
            [],
        )
        problems = unused_requirements_problems(declared, set())
        self.assertEqual(problems, ["dotknewt.called: declared but never included"])

    def test_requirements_shape_rule_accepts_and_rejects_data(self):
        valid = [
            {
                "name": "dotknewt.example",
                "src": "https://github.com/dotknewt/example",
                "version": "release-1",
            }
        ]
        self.assertEqual(requirements_file_shape_problems(valid), [])
        problems = requirements_file_shape_problems(
            [
                {"name": "dotknewt.missing", "src": "https://example.invalid"},
                "not a mapping",
            ]
        )
        self.assertEqual(len(problems), 2)


class RoleDependenciesStaticTests(unittest.TestCase):
    def test_dependencies_are_empty(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    role_meta(role)["dependencies"],
                    [],
                    "declare the role in meta/requirements.yml and include it",
                )

    def test_included_roles_are_declared(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    included_roles_problems(
                        included_role_names(role),
                        declared_role_requirements(role),
                    ),
                    [],
                    "fix meta/main.yml or meta/requirements.yml",
                )

    def test_declared_requirements_are_included(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    unused_requirements_problems(
                        declared_role_requirements(role),
                        included_role_names(role),
                    ),
                    [],
                    "fix meta/requirements.yml and include_role/import_role",
                )

    def test_declared_entries(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    declared_entries_problems(declared_role_requirements(role)),
                    [],
                    "fix meta/main.yml or meta/requirements.yml",
                )

    def test_requirements_file_shape(self):
        for role in role_dirs():
            requirements_path = role / "meta" / "requirements.yml"
            if not requirements_path.is_file():
                continue
            with self.subTest(role=role.name):
                entries = yaml.safe_load(requirements_path.read_text())
                self.assertEqual(
                    requirements_file_shape_problems(entries),
                    [],
                    "fix meta/requirements.yml",
                )


if __name__ == "__main__":
    unittest.main()
