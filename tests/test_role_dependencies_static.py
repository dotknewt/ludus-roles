from pathlib import Path
import tempfile
import unittest

import yaml

from rolelib import (
    declared_role_requirements,
    included_role_names,
    repository_url,
    role_dirs,
    role_meta,
)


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
        if "version" in entry and (
            not isinstance(entry["version"], str) or not entry["version"]
        ):
            problems.append(f"{name}: version must be a non-empty string")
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
    expected_keys = {"name", "src"}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(f"entry {index}: requirement must be a mapping")
            continue
        if set(entry) not in (expected_keys, expected_keys | {"version"}):
            problems.append(
                f"entry {index}: requirement keys must be name, src, optionally version"
            )
    return problems


class DependencyRuleUnitTests(unittest.TestCase):
    def test_included_roles_rule_accepts_and_rejects_data(self):
        declared = {
            "dotknewt.called": {
                "kind": "requirement",
                "src": "https://example.invalid/called",
                "version": "main",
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
            "dotknewt.ludus_docker": {
                "kind": "requirement",
                "src": repository_url("ludus_docker"),
                "version": "main",
            }
        }
        self.assertEqual(declared_entries_problems(valid), [])
        self.assertEqual(
            declared_entries_problems(
                {
                    "dotknewt.ludus_docker": {
                        "kind": "requirement",
                        "src": repository_url("ludus_docker"),
                    }
                }
            ),
            [],
        )
        problems = declared_entries_problems(
            {
                "dotknewt.ludus_docker": {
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
        self.assertEqual(len(problems), 2)
        for version, expected in (
            (None, []),
            ("", ["dotknewt.ludus_docker: version must be a non-empty string"]),
            (2, ["dotknewt.ludus_docker: version must be a non-empty string"]),
            ("main", []),
        ):
            entry = {
                "kind": "requirement",
                "src": repository_url("ludus_docker"),
            }
            if version is not None:
                entry["version"] = version
            self.assertEqual(
                declared_entries_problems({"dotknewt.ludus_docker": entry}),
                expected,
            )
        self.assertEqual(
            declared_entries_problems(
                {
                    "dotknewt.ludus_docker": {
                        "kind": "requirement",
                        "src": repository_url("ludus_docker"),
                        "version": None,
                    }
                }
            ),
            ["dotknewt.ludus_docker: version must be a non-empty string"],
        )

    def test_unused_requirements_rule_accepts_and_rejects_data(self):
        declared = {
            "dotknewt.called": {
                "kind": "requirement",
                "src": "https://example.invalid/called",
                "version": "main",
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
                "version": "main",
            },
            {
                "name": "dotknewt.without_version",
                "src": "https://github.com/dotknewt/without_version",
            },
        ]
        self.assertEqual(requirements_file_shape_problems(valid), [])
        problems = requirements_file_shape_problems(
            [
                {"name": "dotknewt.missing", "src": "https://example.invalid"},
                "not a mapping",
            ]
        )
        self.assertEqual(len(problems), 1)

    def test_versionless_requirement_is_valid_after_parsing(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary) / "role"
            (role / "meta").mkdir(parents=True)
            (role / "meta" / "main.yml").write_text(
                "galaxy_info:\n  role_name: role\ndependencies: []\n"
            )
            (role / "meta" / "requirements.yml").write_text(
                "- name: dotknewt.example\n  src: https://github.com/dotknewt/example\n"
            )
            declared = declared_role_requirements(role)
            self.assertNotIn("version", declared["dotknewt.example"])
            self.assertEqual(declared_entries_problems(declared), [])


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
