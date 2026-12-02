import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import rolelib
import role_readme
import run_role_static_tests

from rolelib import (
    FUNCTION_TAGS,
    GITHUB_BASE,
    LEGACY_REPOSITORIES,
    OS_TAGS,
    ROLE_NAME_PATTERN,
    WINDOWS_CLIENTS,
    argument_options,
    all_role_dirs,
    declared_role_requirements,
    git_environment,
    galaxy_info,
    included_role_names,
    repository_name,
    repository_url,
    role_defaults,
    role_dirs,
    role_meta,
    role_version,
    used_collections,
)

README_COLLECTIONS = {
    "atomic_red_team": ["ansible.windows"],
    "linux_gitlab_ce": ["community.general"],
    "linux_gitlab_runner": [],
    "linux_install_docker": [],
    "linux_k3s_bootstrap": [],
    "linux_logging": [],
    "linux_splunk_server": ["community.general"],
    "ludus_bridge_promisq": [],
    "ludus_install_malcolm": ["ansible.posix", "community.crypto"],
    "ludus_install_minikube": [],
    "ludus_install_remnux": [],
    "ludus_install_sysmon": ["ansible.windows", "community.windows"],
    "ludus_rearm_windows": ["ansible.windows"],
    "splunk_container_logs": ["kubernetes.core"],
    "splunk_forwarder": ["ansible.windows"],
    "windows_logging_policy": ["ansible.windows"],
    "windows_sysinternals": ["ansible.windows", "community.windows"],
}


class RoleLibraryTests(unittest.TestCase):
    def test_uninitialized_role_submodule_is_reported_and_skipped(self):
        for kind in ("missing", "populated", "all-role-dirs"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                roles = root / "ansible" / "roles"
                roles.mkdir(parents=True)
                (root / ".gitmodules").write_text(
                    '[submodule "example"]\n'
                    "\tpath = ansible/roles/example\n"
                    "\turl = https://example.invalid/example\n"
                )
                if kind != "missing":
                    (roles / "example").mkdir()
                if kind == "populated":
                    (roles / "example" / "README").write_text("not initialized\n")
                with mock.patch.dict(
                    rolelib.uninitialized_roles.__globals__, {"ROOT": root}
                ):
                    self.assertEqual(
                        rolelib.declared_submodules(root),
                        {"ansible/roles/example": ("https://example.invalid/example")},
                    )
                    self.assertEqual(rolelib.uninitialized_roles(), ["example"])
                    consumer = (
                        rolelib.all_role_dirs
                        if kind == "all-role-dirs"
                        else rolelib.role_dirs
                    )
                    with self.assertRaisesRegex(
                        unittest.SkipTest,
                        "Role submodules are not checked out",
                    ):
                        consumer()

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            roles = root / "ansible" / "roles"
            (roles / "plain").mkdir(parents=True)
            with mock.patch.dict(
                rolelib.uninitialized_roles.__globals__, {"ROOT": root}
            ):
                self.assertEqual(rolelib.uninitialized_roles(), [])
                self.assertEqual(rolelib.all_role_dirs(), [roles / "plain"])

    def test_cli_tools_report_uninitialized_roles(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            roles = root / "ansible" / "roles"
            roles.mkdir(parents=True)
            (root / ".gitmodules").write_text(
                '[submodule "example"]\n'
                "\tpath = ansible/roles/example\n"
                "\turl = https://example.invalid/example\n"
            )
            for tool in (role_readme, run_role_static_tests):
                with self.subTest(tool=tool.__name__):
                    stderr = io.StringIO()
                    with (
                        mock.patch.dict(tool.role_dirs.__globals__, {"ROOT": root}),
                        mock.patch("sys.stderr", stderr),
                    ):
                        arguments = ["--check"] if tool is role_readme else []
                        self.assertEqual(tool.main(arguments), 2)
                    self.assertIn(
                        "Role submodules are not checked out", stderr.getvalue()
                    )

    def test_constants(self):
        self.assertEqual(GITHUB_BASE, "https://github.com/dotknewt/")
        self.assertEqual(
            FUNCTION_TAGS,
            frozenset(
                {
                    "logging",
                    "monitoring",
                    "testing",
                    "security",
                    "forensics",
                    "networking",
                    "containers",
                    "cicd",
                    "licensing",
                }
            ),
        )
        self.assertEqual(OS_TAGS, ("windows", "linux"))
        self.assertEqual(
            WINDOWS_CLIENTS,
            {
                "2016": "Windows 10",
                "2019": "Windows 10",
                "2022": "Windows 10",
                "2025": "Windows 11",
            },
        )
        self.assertTrue(ROLE_NAME_PATTERN.fullmatch("ludus_new_thing"))
        self.assertIsNone(ROLE_NAME_PATTERN.fullmatch("ludus-NewThing"))

    def test_legacy_repositories_are_distinct(self):
        self.assertEqual(
            set(LEGACY_REPOSITORIES),
            {role.name for role in all_role_dirs()},
        )
        self.assertEqual(
            LEGACY_REPOSITORIES,
            {
                "atomic_red_team": "ludus_atomic_red_team",
                "linux_gitlab_ce": "ludus_gitlab_ce",
                "linux_gitlab_runner": "ludus_gitlab_runner",
                "linux_install_docker": "ludus_docker",
                "linux_k3s_bootstrap": "ludus_k3s_bootstrap",
                "linux_logging": "ludus_logging_linux",
                "linux_splunk_server": "ludus_splunk_server",
                "ludus_bridge_promisq": "ludus_bridge_promisq",
                "ludus_install_malcolm": "ludus_malcolm",
                "ludus_install_minikube": "ludus_minikube",
                "ludus_install_remnux": "ludus_remnux",
                "ludus_install_sysmon": "ludus_sysmon",
                "ludus_rearm_windows": "ludus_rearm_windows",
                "splunk_container_logs": "ludus_splunk_container_logs",
                "splunk_forwarder": "ludus_splunk_forwarder",
                "windows_logging_policy": "ludus_logging_gpo",
                "windows_sysinternals": "ludus_sysinternals",
            },
        )

    def test_repository_names_and_urls(self):
        self.assertEqual(
            repository_url("linux_install_docker"),
            "https://github.com/dotknewt/ludus_docker",
        )
        self.assertEqual(repository_name("ludus_new_thing"), "ludus_new_thing")

    def test_used_collections_match_readme(self):
        for role in all_role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(used_collections(role), README_COLLECTIONS[role.name])

    def test_included_role_names_scan_tasks_and_handlers(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary) / "role"
            (role / "tasks").mkdir(parents=True)
            (role / "handlers").mkdir()
            (role / "tasks" / "main.yml").write_text(
                "- name: Include a role\n"
                "  ansible.builtin.include_role:\n"
                "    name: dotknewt.linux_install_docker\n"
            )
            (role / "handlers" / "main.yml").write_text(
                "- name: Include another role\n"
                "  ansible.builtin.import_role:\n"
                "    name: dotknewt.handler_role\n"
            )
            self.assertEqual(
                included_role_names(role),
                {"dotknewt.linux_install_docker", "dotknewt.handler_role"},
            )

    def test_role_filter(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            roles = root / "ansible" / "roles"
            roles.mkdir(parents=True)
            (roles / "atomic_red_team").mkdir()
            (roles / "other_role").mkdir()
            old_value = os.environ.get("LUDUS_ROLES_ONLY")
            try:
                os.environ["LUDUS_ROLES_ONLY"] = "atomic_red_team"
                with mock.patch.dict(role_dirs.__globals__, {"ROOT": root}):
                    self.assertEqual(role_dirs(), [roles / "atomic_red_team"])
            finally:
                if old_value is None:
                    os.environ.pop("LUDUS_ROLES_ONLY", None)
                else:
                    os.environ["LUDUS_ROLES_ONLY"] = old_value

    def test_role_filter_accepts_multiple_directory_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            roles = root / "ansible" / "roles"
            roles.mkdir(parents=True)
            (roles / "atomic_red_team").mkdir()
            (roles / "linux_logging").mkdir()
            old_value = os.environ.get("LUDUS_ROLES_ONLY")
            try:
                os.environ["LUDUS_ROLES_ONLY"] = " linux_logging, atomic_red_team "
                with mock.patch.dict(role_dirs.__globals__, {"ROOT": root}):
                    self.assertEqual(
                        role_dirs(),
                        [roles / "atomic_red_team", roles / "linux_logging"],
                    )
            finally:
                if old_value is None:
                    os.environ.pop("LUDUS_ROLES_ONLY", None)
                else:
                    os.environ["LUDUS_ROLES_ONLY"] = old_value

    def test_role_filter_rejects_unknown_directory_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            roles = root / "ansible" / "roles"
            roles.mkdir(parents=True)
            (roles / "atomic_red_team").mkdir()
            old_value = os.environ.get("LUDUS_ROLES_ONLY")
            try:
                os.environ["LUDUS_ROLES_ONLY"] = "atomic_red_team,not_a_role"
                with mock.patch.dict(role_dirs.__globals__, {"ROOT": root}):
                    with self.assertRaisesRegex(ValueError, "not_a_role"):
                        role_dirs()
            finally:
                if old_value is None:
                    os.environ.pop("LUDUS_ROLES_ONLY", None)
                else:
                    os.environ["LUDUS_ROLES_ONLY"] = old_value

    def test_role_filter_rejects_empty_value(self):
        old_value = os.environ.get("LUDUS_ROLES_ONLY")
        try:
            os.environ["LUDUS_ROLES_ONLY"] = "  , "
            with self.assertRaisesRegex(ValueError, "LUDUS_ROLES_ONLY"):
                role_dirs()
        finally:
            if old_value is None:
                os.environ.pop("LUDUS_ROLES_ONLY", None)
            else:
                os.environ["LUDUS_ROLES_ONLY"] = old_value

    def test_metadata_defaults_and_argument_options(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with_options = root / "with-options"
            (with_options / "meta").mkdir(parents=True)
            (with_options / "defaults").mkdir()
            (with_options / "meta" / "main.yml").write_text(
                yaml.safe_dump(
                    {
                        "galaxy_info": {"role_name": "ludus_with_options"},
                        "dependencies": [],
                    }
                )
            )
            (with_options / "defaults" / "main.yml").write_text(
                "ludus_with_options_enabled: true\n"
            )
            (with_options / "meta" / "argument_specs.yml").write_text(
                yaml.safe_dump(
                    {
                        "argument_specs": {
                            "main": {
                                "options": {
                                    "ludus_with_options_enabled": {
                                        "type": "bool",
                                        "required": False,
                                        "default": True,
                                        "description": "Enable the role.",
                                    }
                                }
                            }
                        }
                    }
                )
            )
            no_spec = root / "no-spec"
            (no_spec / "meta").mkdir(parents=True)
            (no_spec / "defaults").mkdir()
            (no_spec / "meta" / "main.yml").write_text(
                "galaxy_info:\n  role_name: ludus_no_spec\n"
            )
            (no_spec / "defaults" / "main.yml").write_text(
                "ludus_no_spec_value: value\n"
            )
            empty_spec = root / "empty-spec"
            (empty_spec / "meta").mkdir(parents=True)
            (empty_spec / "meta" / "main.yml").write_text(
                "galaxy_info:\n  role_name: ludus_empty_spec\n"
            )
            (empty_spec / "meta" / "argument_specs.yml").write_text(
                "argument_specs:\n  main:\n    options: {}\n"
            )

            self.assertEqual(
                role_meta(with_options)["galaxy_info"], galaxy_info(with_options)
            )
            self.assertEqual(
                role_defaults(with_options)["ludus_with_options_enabled"], True
            )
            self.assertIn(
                "ludus_with_options_enabled",
                argument_options(with_options),
            )
            self.assertEqual(argument_options(no_spec), {})
            self.assertEqual(argument_options(empty_spec), {})
            self.assertEqual(role_defaults(no_spec)["ludus_no_spec_value"], "value")
            self.assertEqual(role_defaults(empty_spec), {})

    def test_declared_role_dependencies(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary) / "directory-name"
            (role / "meta").mkdir(parents=True)
            (role / "meta" / "main.yml").write_text(
                yaml.safe_dump(
                    {
                        "galaxy_info": {"role_name": "ludus_declared"},
                        "dependencies": [
                            "dotknewt.one",
                            {
                                "role": "dotknewt.two",
                                "src": "https://example.invalid/two",
                                "version": "1.2.3",
                            },
                        ],
                    }
                )
            )
            (role / "meta" / "requirements.yml").write_text(
                yaml.safe_dump(
                    [
                        {
                            "name": "dotknewt.three",
                            "src": "https://example.invalid/three",
                            "version": "2.0.0",
                        }
                    ]
                )
            )
            self.assertEqual(
                declared_role_requirements(role),
                {
                    "dotknewt.one": {
                        "kind": "dependency",
                        "src": None,
                        "version": None,
                    },
                    "dotknewt.two": {
                        "kind": "dependency",
                        "src": "https://example.invalid/two",
                        "version": "1.2.3",
                    },
                    "dotknewt.three": {
                        "kind": "requirement",
                        "src": "https://example.invalid/three",
                        "version": "2.0.0",
                    },
                },
            )

    def test_role_meta_rejects_missing_or_non_mapping_document(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary) / "different-directory"
            with self.assertRaises(FileNotFoundError):
                role_meta(role)
            (role / "meta").mkdir(parents=True)
            (role / "meta" / "main.yml").write_text("- not a mapping\n")
            with self.assertRaisesRegex(
                ValueError, re.escape(str(role / "meta" / "main.yml"))
            ):
                role_meta(role)

    def test_declared_requirements_reject_malformed_inputs(self):
        cases = [
            ({"dependencies": {}}, None, "dependencies"),
            ({"dependencies": [1]}, None, "dependency"),
            (
                {"dependencies": [{"src": "https://example.invalid"}]},
                None,
                "role or name",
            ),
            ({"dependencies": [{"role": "dotknewt.bad", "src": 1}]}, None, "src"),
            (
                {"dependencies": [{"role": "dotknewt.bad", "version": 1}]},
                None,
                "version",
            ),
            ({}, {"roles": []}, "requirements"),
            ({}, ["dotknewt.bad"], "requirement"),
            ({}, [{"src": "https://example.invalid"}], "name"),
            (
                {},
                [{"name": "dotknewt.bad", "src": 1}],
                "src",
            ),
            (
                {},
                [{"name": "dotknewt.bad", "version": 1}],
                "version",
            ),
        ]
        for meta, requirements, expected in cases:
            with self.subTest(meta=meta, requirements=requirements):
                with tempfile.TemporaryDirectory() as temporary:
                    role = self._write_role(Path(temporary), meta, requirements)
                    requirements_path = role / "meta" / "requirements.yml"
                    with self.assertRaisesRegex(
                        ValueError,
                        rf"{re.escape(str(requirements_path if requirements is not None else role / 'meta' / 'main.yml'))}.*{expected}",
                    ):
                        declared_role_requirements(role)

    def test_declared_requirements_reject_duplicate_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary),
                {"dependencies": ["dotknewt.same"]},
                [{"name": "dotknewt.same"}],
            )
            path = role / "meta" / "requirements.yml"
            with self.assertRaisesRegex(ValueError, re.escape(str(path))):
                declared_role_requirements(role)

    def test_role_version_rejects_parent_work_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            self._init_git_repo(repo, "1.2.3")
            subdirectory = repo / "role-directory"
            subdirectory.mkdir()
            with self.assertRaisesRegex(ValueError, "not its own git work tree"):
                role_version(subdirectory)

    def test_used_collections_only_scans_task_and_handler_modules(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary) / "role"
            (role / "tasks").mkdir(parents=True)
            (role / "handlers").mkdir()
            (role / "defaults").mkdir()
            (role / "tasks" / "main.yml").write_text(
                "- name: Use a collection module\n"
                "  community.general.ufw:\n"
                "    state: enabled\n"
                "  app.kubernetes.io/name: ignored label\n"
            )
            (role / "handlers" / "main.yml").write_text(
                "- name: Use a builtin module\n"
                "  ansible.builtin.debug:\n"
                "    msg: done\n"
            )
            (role / "defaults" / "main.yml").write_text(
                "example.collection.module: ignored\n"
            )
            from rolelib import used_collections

            self.assertEqual(used_collections(role), ["community.general"])

    def test_role_version_uses_single_bare_semver_tag_at_head(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary)
            self._init_git_repo(role, "1.2.3")
            self.assertEqual(role_version(role), "1.2.3")

    def test_role_version_rejects_missing_invalid_or_ambiguous_tags(self):
        for tags, expected in (
            ([], "no tag"),
            (["v1.2.3"], "no bare tag"),
            (["1.2.3", "2.0.0"], "two bare tags"),
        ):
            with self.subTest(tags=tags):
                with tempfile.TemporaryDirectory() as temporary:
                    role = Path(temporary)
                    self._init_git_repo(role)
                    for tag in tags:
                        self._git(role, "tag", tag)
                    with self.assertRaises(ValueError):
                        role_version(role)

    @staticmethod
    def _git(repo, *args):
        return subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            cwd=repo,
            check=True,
            text=True,
            capture_output=True,
            env=git_environment(isolated=True),
        )

    @classmethod
    def _init_git_repo(cls, repo, tag=None):
        (repo / "README").write_text("role\n")
        cls._git(repo, "init", "-q")
        cls._git(repo, "config", "user.name", "Role Library Test")
        cls._git(repo, "config", "user.email", "rolelib@example.invalid")
        cls._git(repo, "add", ".")
        cls._git(repo, "commit", "-qm", "initial")
        if tag is not None:
            cls._git(repo, "tag", tag)

    @staticmethod
    def _write_role(parent, meta, requirements=None):
        role = parent / "different-directory"
        (role / "meta").mkdir(parents=True)
        (role / "meta" / "main.yml").write_text(yaml.safe_dump(meta))
        if requirements is not None:
            (role / "meta" / "requirements.yml").write_text(
                yaml.safe_dump(requirements)
            )
        return role


if __name__ == "__main__":
    unittest.main()
