from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rolelib import ROOT, git_environment, require_initialized_roles
import pins
from pins import (
    dependency_branch_violations,
    pin_tag_violations,
    pin_violations,
    submodule_state,
)


class RolePinTests(unittest.TestCase):
    def test_submodule_state_reports_initialized_and_uninitialized_roles(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            repo = Path(temporary) / "repo"
            self._init_repo(source)
            self._write(source / "README", "role\n")
            self._commit(source, "role")
            self._init_repo(repo)
            (repo / "ansible" / "roles").mkdir(parents=True)
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(source),
                "ansible/roles/example",
            )
            self._commit(repo, "mount role")
            self.assertEqual(
                submodule_state(repo),
                {"example": "ok"},
            )
            shutil.rmtree(repo / "ansible" / "roles" / "example")
            (repo / "ansible" / "roles" / "example").mkdir(parents=True)
            self.assertEqual(
                submodule_state(repo),
                {"example": "uninitialized"},
            )

    def test_pin_tag_requirements(self):
        cases = (
            ([], "found: <none>"),
            (["v1.2.3"], "v1.2.3"),
            (["release"], "release"),
            (["1.2.3", "1.2.4"], "1.2.3, 1.2.4"),
        )
        for tags, expected in cases:
            with self.subTest(tags=tags), tempfile.TemporaryDirectory() as temporary:
                repo = self._make_pinned_repo(Path(temporary), tags)
                problems = pin_violations(repo, "HEAD")
                self.assertEqual(len(problems), 1)
                self.assertIn("example", problems[0])
                self.assertIn(expected, problems[0])

    def test_pin_must_be_greater_than_changed_base_pin(self):
        for new_version, expected_problem, expected_text in (
            ("1.0.9", True, "not greater than base version 1.1.0"),
            ("1.2.0", False, None),
        ):
            with (
                self.subTest(new_version=new_version),
                tempfile.TemporaryDirectory() as temporary,
            ):
                repo = self._make_pinned_repo(Path(temporary), ["1.1.0"])
                base = self._head(repo)
                source = Path(temporary) / "source"
                self._add_source_commit(source, new_version)
                self._update_pin(repo, source)
                problems = pin_violations(repo, base)
                self.assertEqual(bool(problems), expected_problem)
                if expected_text is not None:
                    self.assertIn(expected_text, problems[0])

    def test_unchanged_pin_still_requires_one_tag_but_not_a_bump(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = self._make_pinned_repo(Path(temporary), ["1.1.0"])
            base = self._head(repo)
            self.assertEqual(pin_violations(repo, base), [])
            source = Path(temporary) / "source"
            self._git(source, "tag", "-d", "1.1.0")
            self._git(
                repo / "ansible" / "roles" / "example",
                "tag",
                "-d",
                "1.1.0",
            )
            problems = pin_violations(repo, base)
            self.assertEqual(len(problems), 1)
            self.assertIn("pinned commit must have exactly one", problems[0])

    def test_base_vendored_version_is_used_for_pin_bump(self):
        for new_version, expected_problem in (("1.0.0", True), ("1.1.0", False)):
            with (
                self.subTest(new_version=new_version),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                repo = root / "repo"
                self._init_repo(repo)
                role = repo / "ansible" / "roles" / "example"
                (role / "meta").mkdir(parents=True)
                self._write(role / "meta" / "version.yml", "version: 1.0.0\n")
                self._commit(repo, "vendored role")
                base = self._head(repo)
                source = root / "source"
                self._init_repo(source)
                self._write(source / "README", "role\n")
                self._commit(source, "role")
                self._git(source, "tag", new_version)
                self._git(repo, "rm", "-q", "-r", "ansible/roles/example")
                self._git(
                    repo,
                    "-c",
                    "protocol.file.allow=always",
                    "submodule",
                    "add",
                    str(source),
                    "ansible/roles/example",
                )
                self._commit(repo, "replace vendored role")
                problems = pin_violations(repo, base)
                self.assertEqual(bool(problems), expected_problem)
                if expected_problem:
                    self.assertIn("not greater than base version 1.0.0", problems[0])

    def test_base_vendored_equal_version_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            self._init_repo(repo)
            role = repo / "ansible" / "roles" / "example"
            (role / "meta").mkdir(parents=True)
            self._write(role / "meta" / "version.yml", "version: 1.1.0\n")
            self._commit(repo, "vendored role")
            base = self._head(repo)
            source = root / "source"
            self._init_repo(source)
            self._write(source / "README", "role\n")
            self._commit(source, "role")
            self._git(source, "tag", "1.1.0")
            self._git(repo, "rm", "-q", "-r", "ansible/roles/example")
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(source),
                "ansible/roles/example",
            )
            self._commit(repo, "replace vendored role")
            problems = pin_violations(repo, base)
            self.assertEqual(len(problems), 1)
            self.assertIn("not greater than base version 1.1.0", problems[0])

    def test_vendored_git_error_is_reported_with_role_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            self._init_repo(repo)
            role = repo / "ansible" / "roles" / "example"
            (role / "meta").mkdir(parents=True)
            self._write(role / "meta" / "version.yml", "version: 1.0.0\n")
            self._commit(repo, "vendored role")
            base = self._head(repo)
            source = root / "source"
            self._init_repo(source)
            self._write(source / "README", "role\n")
            self._commit(source, "role")
            self._git(source, "tag", "1.1.0")
            self._git(repo, "rm", "-q", "-r", "ansible/roles/example")
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(source),
                "ansible/roles/example",
            )
            self._commit(repo, "replace vendored role")
            original_run = pins._run

            def failing_show(path, *args):
                if args and args[0] == "show":
                    return subprocess.CompletedProcess(
                        ["git", *args],
                        1,
                        "",
                        "fatal: synthetic show failure\n",
                    )
                return original_run(path, *args)

            with mock.patch.object(pins, "_run", side_effect=failing_show):
                problems = pin_violations(repo, base)
            self.assertEqual(problems, ["example: fatal: synthetic show failure"])

    def test_invalid_base_revision_raises(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = self._make_pinned_repo(Path(temporary), ["1.0.0"])
            with self.assertRaisesRegex(ValueError, "invalid revision"):
                pin_violations(repo, "not-a-revision")

    def test_missing_base_pin_object_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            self._init_repo(source)
            self._write(source / "README", "old\n")
            self._commit(source, "old")
            old = self._head(source)
            self._git(source, "tag", "1.0.0")
            self._write(source / "README", "new\n")
            self._commit(source, "new")
            self._git(source, "tag", "1.1.0")

            repo = root / "repo"
            self._init_repo(repo)
            (repo / "ansible" / "roles").mkdir(parents=True)
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(source),
                "ansible/roles/example",
            )
            self._git(repo / "ansible" / "roles" / "example", "checkout", "-q", old)
            self._git(repo, "add", "ansible/roles/example")
            self._commit(repo, "base pin")
            base = self._head(repo)

            shallow = root / "shallow"
            self._git(
                root,
                "-c",
                "protocol.file.allow=always",
                "clone",
                "--depth",
                "1",
                f"file://{source}",
                str(shallow),
            )
            self._git(repo, "rm", "-q", "-r", "ansible/roles/example")
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                "--name",
                "example-shallow",
                str(shallow),
                "ansible/roles/example",
            )
            self._commit(repo, "shallow current pin")
            problems = pin_violations(repo, base)
            self.assertEqual(len(problems), 1)
            self.assertIn(
                "example: base pin "
                f"{old[:7]} is not available in this clone; fetch full history "
                "to compare versions",
                problems[0],
            )

    def test_branch_pins(self):
        require_initialized_roles()
        state = submodule_state(ROOT)
        if not any(value == "ok" for value in state.values()):
            self.skipTest("roles are vendored directories, not submodules")
        base_ref = None
        for reference in ("main", "origin/main"):
            result = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", f"{reference}^{{commit}}"],
                cwd=ROOT,
                text=True,
                capture_output=True,
                env=git_environment(),
            )
            if result.returncode == 0:
                base_ref = reference
                break
            if result.returncode != 1:
                self.fail(self._git_error(result))
        if base_ref is None:
            tag_problems = pin_tag_violations(ROOT)
            self.assertEqual(
                tag_problems,
                [],
                "version tags checked; no main base for greater-than comparison",
            )
            self.skipTest(
                "no main or origin/main base; skipped greater-than-base comparison"
            )
        merge_base = subprocess.run(
            ["git", "merge-base", "HEAD", base_ref],
            cwd=ROOT,
            text=True,
            capture_output=True,
            env=git_environment(),
        )
        if merge_base.returncode == 1:
            tag_problems = pin_tag_violations(ROOT)
            self.assertEqual(
                tag_problems,
                [],
                "version tags checked; no common ancestor for greater-than comparison",
            )
            self.skipTest("no common ancestor; skipped greater-than-base comparison")
        if merge_base.returncode:
            self.fail(self._git_error(merge_base))
        base = merge_base.stdout.strip()
        if base == self._head(ROOT):
            tag_problems = pin_tag_violations(ROOT)
            self.assertEqual(
                tag_problems, [], "version tags checked; merge-base is HEAD"
            )
            self.skipTest("merge-base is HEAD; skipped greater-than-base comparison")
        self.assertEqual(pin_violations(ROOT, base), [])

    def test_dependency_branch_is_present_and_contains_pin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = self._make_role_repository(root / "target", "target")
            self._git(target, "branch", "release-1")
            dependent = self._make_role_repository(
                root / "dependent",
                "dependent",
                "- name: dotknewt.target\n"
                "  src: https://example.invalid/target\n"
                "  version: release-1\n",
            )
            repo = self._make_parent_with_roles(root / "source", target, dependent)
            self.assertEqual(dependency_branch_violations(repo), [])

    def test_dependency_branch_must_exist_and_contain_pin(self):
        for mode in ("missing", "does-not-contain"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                target = self._make_role_repository(root / "target", "target")
                if mode == "does-not-contain":
                    old = self._head(target)
                    self._git(target, "branch", "release-1", old)
                    self._write(target / "README", "new\n")
                    self._commit(target, "new target")
                dependent = self._make_role_repository(
                    root / "dependent",
                    "dependent",
                    "- name: dotknewt.target\n"
                    "  src: https://example.invalid/target\n"
                    "  version: release-1\n",
                )
                repo = self._make_parent_with_roles(root / "source", target, dependent)
                if mode == "missing":
                    self._git(
                        repo / "ansible" / "roles" / "target",
                        "fetch",
                        "--depth",
                        "1",
                        "origin",
                        "HEAD",
                    )
                    self._git(
                        repo / "ansible" / "roles" / "target",
                        "update-ref",
                        "-d",
                        "refs/remotes/origin/release-1",
                    )
                problems = dependency_branch_violations(repo)
                self.assertEqual(len(problems), 1)
                if mode == "missing":
                    self.assertIn(
                        "missing remote-tracking branch origin/release-1 "
                        "(shallow or single-branch clone?)",
                        problems[0],
                    )
                else:
                    self.assertIn(
                        "origin/release-1 does not contain pinned commit",
                        problems[0],
                    )

    def test_pin_and_dependency_checks_report_uninitialized_roles(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = self._make_role_repository(root / "target", "target")
            dependency = (
                "- name: dotknewt.target\n"
                "  src: https://example.invalid/target\n"
                "  version: release-1\n"
            )
            dependent = self._make_role_repository(
                root / "dependent", "dependent", dependency
            )
            repo = self._make_parent_with_roles(root / "source", target, dependent)
            second = self._make_role_repository(root / "second", "second", dependency)
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(second),
                "ansible/roles/second",
            )
            self._commit(repo, "add second dependent")
            shutil.rmtree(repo / "ansible" / "roles" / "target")
            (repo / "ansible" / "roles" / "target").mkdir()
            pin_problems = pin_violations(repo, "HEAD")
            branch_problems = dependency_branch_violations(repo)
            self.assertIn("target: submodule is not checked out", pin_problems)
            self.assertEqual(
                branch_problems.count("target: submodule is not checked out"),
                1,
            )

    def test_dependency_on_vendored_role_is_not_a_submodule(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = self._make_role_repository(root / "target", "target")
            dependent = self._make_role_repository(
                root / "dependent",
                "dependent",
                "- name: dotknewt.target\n"
                "  src: https://example.invalid/target\n"
                "  version: release-1\n",
            )
            repo = root / "source"
            self._init_repo(repo)
            roles = repo / "ansible" / "roles"
            (roles / "target" / "meta").mkdir(parents=True)
            self._write(
                roles / "target" / "meta" / "main.yml",
                (target / "meta" / "main.yml").read_text(),
            )
            (roles).mkdir(exist_ok=True)
            self._git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(dependent),
                "ansible/roles/dependent",
            )
            self._commit(repo, "vendored target and dependent")
            problems = dependency_branch_violations(repo)
            self.assertEqual(problems, ["target: is not a submodule"])

    @classmethod
    def _make_pinned_repo(cls, root, tags):
        source = root / "source"
        repo = root / "repo"
        cls._init_repo(source)
        cls._write(source / "README", "role\n")
        cls._commit(source, "role")
        for tag in tags:
            cls._git(source, "tag", tag)
        cls._init_repo(repo)
        (repo / "ansible" / "roles").mkdir(parents=True)
        cls._git(
            repo,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            str(source),
            "ansible/roles/example",
        )
        cls._commit(repo, "mount role")
        return repo

    @classmethod
    def _make_role_repository(cls, path, name, dependencies="[]\n"):
        cls._init_repo(path)
        (path / "meta").mkdir()
        dependency_text = " []\n" if dependencies == "[]\n" else "\n" + dependencies
        cls._write(
            path / "meta" / "main.yml",
            f"galaxy_info:\n  role_name: {name}\ndependencies:" + dependency_text,
        )
        cls._commit(path, "role")
        return path

    @classmethod
    def _make_parent_with_roles(cls, path, target, dependent):
        cls._init_repo(path)
        (path / "ansible" / "roles").mkdir(parents=True)
        for source, name in ((target, "target"), (dependent, "dependent")):
            cls._git(
                path,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(source),
                f"ansible/roles/{name}",
            )
        cls._commit(path, "mount roles")
        return path

    @classmethod
    def _add_source_commit(cls, source, version):
        cls._write(source / "README", f"{version}\n")
        cls._commit(source, version)
        cls._git(source, "tag", "-f", version)

    @classmethod
    def _update_pin(cls, repo, source):
        submodule = repo / "ansible" / "roles" / "example"
        cls._git(submodule, "fetch", "--tags", "--force")
        cls._git(submodule, "checkout", "-q", cls._head(source))
        cls._git(repo, "add", "ansible/roles/example")
        cls._commit(repo, "move pin")

    @staticmethod
    def _write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    @classmethod
    def _init_repo(cls, path):
        path.mkdir(parents=True, exist_ok=True)
        cls._git(path, "init", "-q")
        cls._git(path, "config", "user.name", "Pin Test")
        cls._git(path, "config", "user.email", "pin-test@example.invalid")

    @classmethod
    def _commit(cls, repo, message):
        cls._git(repo, "add", ".")
        cls._git(repo, "commit", "-qm", message)

    @classmethod
    def _head(cls, repo):
        return cls._git(repo, "rev-parse", "HEAD").stdout.strip()

    @staticmethod
    def _git_error(result):
        text = (result.stderr or result.stdout or "").strip()
        return next(iter(text.splitlines()), "git command failed")

    @classmethod
    def _git(cls, repo, *args):
        return subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "tag.gpgsign=false",
                *args,
            ],
            cwd=repo,
            check=True,
            text=True,
            capture_output=True,
            env=git_environment(isolated=True),
        )


if __name__ == "__main__":
    unittest.main()
