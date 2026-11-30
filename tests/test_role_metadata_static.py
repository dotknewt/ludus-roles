import re
import unittest

import yaml

from rolelib import ROOT, galaxy_info, role_dirs

EXPECTED_ROLES = {
    "atomic_red_team",
    "linux_gitlab_ce",
    "linux_gitlab_runner",
    "linux_install_docker",
    "linux_k3s_bootstrap",
    "linux_logging",
    "linux_splunk_server",
    "ludus_bridge_promisq",
    "ludus_install_malcolm",
    "ludus_install_minikube",
    "ludus_install_remnux",
    "ludus_install_sysmon",
    "ludus_rearm_windows",
    "splunk_container_logs",
    "splunk_forwarder",
    "windows_logging_policy",
    "windows_sysinternals",
}


class RoleMetadataStaticTests(unittest.TestCase):
    def test_directory_matches_role_name(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(galaxy_info(role)["role_name"], role.name)

    def test_author_and_license(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                info = galaxy_info(role)
                self.assertEqual(info["author"], "dotknewt")
                self.assertEqual(info["license"], "AGPL-3.0-or-later")

    def test_no_per_role_license_file(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(list(role.glob("LICENSE*")), [])

    def test_internal_role_refs_are_prefixed(self):
        role_names = {role.name for role in role_dirs()}
        for role in role_dirs():
            meta = yaml.safe_load((role / "meta" / "main.yml").read_text())
            dependencies = meta.get("dependencies", [])
            for dependency in dependencies:
                name = dependency if isinstance(dependency, str) else dependency["role"]
                if name.split(".", 1)[-1] in role_names:
                    self.assertTrue(name.startswith("dotknewt."), (role.name, name))
            for task_file in role.glob("tasks/**/*.yml"):
                text = task_file.read_text()
                names = re.findall(
                    r"(?:include_role|import_role):\s*\{?\s*name:\s*['\"]?([^,'\"\s}]+)",
                    text,
                )
                names.extend(
                    re.findall(
                        r"(?:include_role|import_role):\s*\n\s+name:\s*['\"]?([^#\s'\"]+)",
                        text,
                    )
                )
                for name in names:
                    if name in role_names:
                        self.fail(f"{role.name}: unprefixed task role {name}")

    def test_expected_role_set(self):
        self.assertEqual({role.name for role in role_dirs()}, EXPECTED_ROLES)

    def test_source_manifest(self):
        self.assertEqual(
            yaml.safe_load((ROOT / "source.yml").read_text()),
            {
                "manifest_version": 1,
                "name": "dotknewt ludus-roles",
                "description": "Ansible roles for Ludus ranges by dotknewt",
                "authors": ["dotknewt"],
                "homepage": "https://github.com/dotknewt/ludus-roles",
                "license": "AGPL-3.0-or-later",
            },
        )


if __name__ == "__main__":
    unittest.main()
