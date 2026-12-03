from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rolelib import ROOT, git_environment, require_initialized_roles
from pins import pin_violations, submodule_state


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
            self.assertEqual(submodule_state(repo), {"example": "ok"})
            shutil.rmtree(repo / "ansible" / "roles" / "example")
            (repo / "ansible" / "roles" / "example").mkdir(parents=True)
            self.assertEqual(
                submodule_state(repo),
                {"example": "uninitialized"},
            )

    def test_declared_role_missing_from_tree_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "target")
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "target"
            )
            shutil.rmtree(repo / "ansible" / "roles" / "target")
            self._git(repo, "update-index", "--force-remove", "ansible/roles/target")
            self._commit(repo, "remove target from tree")

            self.assertEqual(
                pin_violations(repo),
                (
                    ["target: declared in .gitmodules but not present in the tree"],
                    [],
                ),
            )

    def test_pin_on_origin_main_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "example")
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "example"
            )
            self.assertEqual(pin_violations(repo), ([], []))

    def test_local_only_pin_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "example")
            self._write(source / "README", "local only\n")
            self._commit(source, "local only")
            local_only = self._head(source)
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "example"
            )
            self.assertEqual(
                pin_violations(repo),
                (
                    [
                        "example: pin "
                        f"{local_only[:7]} is not on origin/main; fetch the role "
                        "if origin/main is stale"
                    ],
                    [],
                ),
            )

    def test_fully_qualified_remote_ref_detects_local_only_pin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "example")
            self._write(source / "README", "local only\n")
            self._commit(source, "local only")
            local_only = self._head(source)
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "example"
            )
            self._git(
                repo / "ansible" / "roles" / "example",
                "tag",
                "origin/main",
                local_only,
            )
            self.assertEqual(
                pin_violations(repo),
                (
                    [
                        "example: pin "
                        f"{local_only[:7]} is not on origin/main; fetch the role "
                        "if origin/main is stale"
                    ],
                    [],
                ),
            )

    def test_missing_origin_main_is_skipped_with_reason(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "example")
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "example"
            )
            self._git(
                repo / "ansible" / "roles" / "example",
                "remote",
                "remove",
                "origin",
            )
            self.assertEqual(
                pin_violations(repo),
                ([], ["example: origin/main not available; fetch the role"]),
            )

    def test_untagged_pin_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "example")
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "example"
            )
            self._write(source / "README", "newer\n")
            self._commit(source, "newer")
            advanced = self._head(source)
            self._git(source, "push", "-q", "origin", "main")
            role = repo / "ansible" / "roles" / "example"
            self._git(role, "fetch", "-q", "origin", "main")
            self.assertNotEqual(advanced, pushed)
            self.assertEqual(pin_violations(repo), ([], []))

    def test_missing_pin_object_reports_git_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "example")
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "example"
            )
            missing = "1" * 40
            self._git(
                repo,
                "update-index",
                "--cacheinfo",
                f"160000,{missing},ansible/roles/example",
            )
            self._git(repo, "commit", "-qm", "use missing pin")

            violations, skipped = pin_violations(repo)

            self.assertEqual(skipped, [])
            self.assertEqual(len(violations), 1)
            self.assertIn("example: ", violations[0])
            self.assertIn("fatal:", violations[0])

    def test_branch_pins(self):
        require_initialized_roles()
        state = submodule_state(ROOT)
        if not any(value == "ok" for value in state.values()):
            self.skipTest("roles are vendored directories, not submodules")
        violations, skipped = pin_violations(ROOT)
        if violations:
            self.fail("\n".join(violations))
        if skipped:
            self.skipTest("\n".join(skipped))

    def test_pin_check_reports_uninitialized_roles(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, origin, pushed = self._make_role_with_origin(root, "target")
            repo = self._make_parent_with_role(
                root / "repo", source, origin, pushed, "target"
            )
            shutil.rmtree(repo / "ansible" / "roles" / "target")
            (repo / "ansible" / "roles" / "target").mkdir()
            violations, skipped = pin_violations(repo)
            self.assertEqual(skipped, [])
            self.assertEqual(
                violations,
                ["target: submodule is not checked out"],
            )

    @classmethod
    def _make_role_with_origin(cls, root, name):
        source = root / name
        origin = root / f"{name}.git"
        role = cls._make_role_repository(source, name)
        cls._git(origin.parent, "init", "-q", "--bare", origin)
        cls._git(role, "remote", "add", "origin", str(origin))
        cls._git(role, "push", "-q", "-u", "origin", "main")
        return role, origin, cls._head(role)

    @classmethod
    def _make_role_repository(cls, path, name):
        cls._init_repo(path)
        (path / "meta").mkdir()
        cls._write(
            path / "meta" / "main.yml",
            f"galaxy_info:\n  role_name: {name}\ndependencies: []\n",
        )
        cls._commit(path, "role")
        cls._git(path, "branch", "-M", "main")
        return path

    @classmethod
    def _make_parent_with_role(cls, path, source, origin, remote_main, name):
        cls._init_repo(path)
        (path / "ansible" / "roles").mkdir(parents=True)
        cls._git(
            path,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            str(source),
            f"ansible/roles/{name}",
        )
        role = path / "ansible" / "roles" / name
        cls._git(role, "remote", "set-url", "origin", str(origin))
        cls._git(role, "update-ref", "refs/remotes/origin/main", remote_main)
        cls._commit(path, "mount role")
        return path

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
