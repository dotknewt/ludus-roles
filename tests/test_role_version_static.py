#!/usr/bin/env python3
"""Static and git-history checks for source-local role versions."""

from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

from rolelib import ROOT, role_dirs, role_version
from versioning import changed_roles_without_bump, parse_semver


class RoleVersionStatic(unittest.TestCase):
    def test_every_role_has_semver_version(self):
        roles = role_dirs()
        self.assertTrue(roles)
        for role in roles:
            with self.subTest(role=role.name):
                version_path = role / "meta" / "version.yml"
                self.assertTrue(version_path.is_file())
                self.assertEqual(parse_semver(role_version(role)), (1, 0, 0))
                self.assertEqual(
                    yaml.safe_load(version_path.read_text()),
                    {"version": "1.0.0"},
                )

    def test_parse_semver(self):
        self.assertEqual(parse_semver("1.2.3"), (1, 2, 3))
        for value in ("1.2", "v1.2.3", "1.2.3-rc1"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_semver(value)

    def test_bump_check_in_temp_repo(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)

            def git(*args):
                return subprocess.run(
                    ["git", *args],
                    cwd=repo,
                    check=True,
                    text=True,
                    capture_output=True,
                )

            role = repo / "ansible" / "roles" / "r"
            (role / "meta").mkdir(parents=True)
            (role / "tasks").mkdir()
            (role / "meta" / "version.yml").write_text("version: 1.0.0\n")
            (role / "tasks" / "main.yml").write_text("- debug: msg=one\n")
            git("init", "-q")
            git("config", "user.name", "Version Test")
            git("config", "user.email", "version-test@example.invalid")
            git("add", ".")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD").stdout.strip()

            git("switch", "-qc", "unbumped")
            (role / "tasks" / "main.yml").write_text("- debug: msg=two\n")
            git("add", ".")
            git("commit", "-qm", "unbumped")
            self.assertEqual(changed_roles_without_bump(repo, base), ["r"])

            git("switch", "-q", "-C", "bumped", base)
            (role / "tasks" / "main.yml").write_text("- debug: msg=two\n")
            (role / "meta" / "version.yml").write_text("version: 1.0.1\n")
            git("add", ".")
            git("commit", "-qm", "bumped")
            self.assertEqual(changed_roles_without_bump(repo, base), [])

            git("switch", "-q", "-C", "lowered", base)
            (role / "tasks" / "main.yml").write_text("- debug: msg=two\n")
            (role / "meta" / "version.yml").write_text("version: 0.9.0\n")
            git("add", ".")
            git("commit", "-qm", "lowered")
            self.assertEqual(changed_roles_without_bump(repo, base), ["r"])

            git("switch", "-q", "-C", "new-role", base)
            new_role = repo / "ansible" / "roles" / "new"
            (new_role / "meta").mkdir(parents=True)
            (new_role / "tasks").mkdir()
            (new_role / "meta" / "version.yml").write_text("version: 1.0.0\n")
            (new_role / "tasks" / "main.yml").write_text("- debug: msg=new\n")
            git("add", ".")
            git("commit", "-qm", "new role")
            self.assertEqual(changed_roles_without_bump(repo, base), [])

            git("switch", "-q", "-C", "unchanged", base)
            self.assertEqual(changed_roles_without_bump(repo, base), [])

    def test_branch_bumps_versions(self):
        merge_base = subprocess.run(
            ["git", "merge-base", "HEAD", "main"],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if merge_base.returncode != 0:
            self.skipTest("main branch is missing")
        base = merge_base.stdout.strip()
        if (
            base
            == subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip()
        ):
            self.skipTest("merge-base with main equals HEAD")
        self.assertEqual(changed_roles_without_bump(ROOT, base), [])


if __name__ == "__main__":
    unittest.main()
