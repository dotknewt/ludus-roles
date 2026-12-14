import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import galaxy_release


class GalaxyReleaseTests(unittest.TestCase):
    def make_root(self, *roles):
        temporary = tempfile.TemporaryDirectory()
        root = Path(temporary.name)
        role_root = root / "ansible" / "roles"
        role_root.mkdir(parents=True)
        for role in roles:
            (role_root / role).mkdir()
        self.addCleanup(temporary.cleanup)
        return root

    def run_main(self, root, arguments, refs, lookup, importer=None):
        output = io.StringIO()
        errors = io.StringIO()
        if importer is None:
            importer = mock.Mock(return_value=(0, ""))
        with contextlib.redirect_stderr(errors):
            result = galaxy_release.main(
                arguments,
                root=root,
                refs=refs,
                lookup=lookup,
                importer=importer,
                out=output,
            )
        return result, output.getvalue(), errors.getvalue(), importer

    def test_parse_ls_remote_peels_annotated_tag(self):
        refs = galaxy_release.parse_ls_remote(
            "aaa refs/heads/main\nbbb refs/tags/2.0.0\nccc refs/tags/2.0.0^{}\n"
        )
        self.assertEqual(refs, galaxy_release.RemoteRefs("aaa", "2.0.0", "ccc"))

    def test_parse_ls_remote_orders_versions_numerically(self):
        refs = galaxy_release.parse_ls_remote(
            "a refs/tags/2.0.9\n"
            "b refs/tags/2.0.10\n"
            "c refs/tags/v3.0.0\n"
            "d refs/tags/release-2\n"
        )
        self.assertEqual(refs.tag, "2.0.10")

    def test_parse_galaxy_reads_commit_and_versions(self):
        role = galaxy_release.parse_galaxy(
            {
                "count": 1,
                "results": [
                    {
                        "commit": "6bf1",
                        "summary_fields": {
                            "versions": [{"name": "1.1.0"}, {"name": "2.0.0"}]
                        },
                    }
                ],
            }
        )
        self.assertEqual(role, galaxy_release.GalaxyRole("6bf1", ("2.0.0", "1.1.0")))

    def test_parse_galaxy_count_zero_is_none(self):
        self.assertIsNone(galaxy_release.parse_galaxy({"count": 0, "results": []}))

    def test_parse_galaxy_rejects_unexpected_count(self):
        with self.assertRaises(galaxy_release.LookupFailed):
            galaxy_release.parse_galaxy({"count": 2, "results": []})

    def test_remote_refs_rejects_empty_role_inside_parent_checkout(self):
        root = self.make_root("empty")
        origin = root / "origin.git"
        subprocess.run(
            ["git", "init", "--bare", "--quiet", str(origin)],
            check=True,
        )
        subprocess.run(
            ["git", "init", "--quiet", str(root)],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(root), "remote", "add", "origin", str(origin)],
            check=True,
        )
        with self.assertRaises(galaxy_release.LookupFailed):
            galaxy_release.remote_refs(root / "ansible" / "roles" / "empty")

    def test_galaxy_lookup_rejects_null_commit(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = (
            b'{"count": 1, "results": [{"commit": null, '
            b'"summary_fields": {"versions": []}}]}'
        )
        with mock.patch.object(
            galaxy_release.urllib.request, "urlopen", return_value=response
        ):
            with self.assertRaises(galaxy_release.LookupFailed):
                galaxy_release.galaxy_lookup("broken")

    def test_status_table(self):
        refs = galaxy_release.RemoteRefs("main", "1.0.0", "tag")
        galaxy = galaxy_release.GalaxyRole("main", ("1.0.0",))
        self.assertEqual(galaxy_release.status(refs, galaxy, True), "current")
        self.assertEqual(
            galaxy_release.status(
                galaxy_release.RemoteRefs("main", "1.1.0", "tag"),
                galaxy_release.GalaxyRole("main", ("1.0.0",)),
                True,
            ),
            "behind",
        )
        self.assertEqual(
            galaxy_release.status(
                refs, galaxy_release.GalaxyRole("other", ("1.0.0",)), True
            ),
            "behind",
        )
        self.assertEqual(galaxy_release.status(refs, None, True), "unpublished")
        self.assertEqual(galaxy_release.status(None, galaxy, True), "unknown")
        self.assertEqual(galaxy_release.status(refs, galaxy, False), "unknown")

    def test_plan_lists_all_roles_and_calls_no_importer(self):
        root = self.make_root("zulu", "alpha")
        states = {
            "alpha": (
                galaxy_release.RemoteRefs("abcdef012345", "1.0.0", "abcdef012345"),
                galaxy_release.GalaxyRole("abcdef012345", ("1.0.0",)),
            ),
            "zulu": (
                galaxy_release.RemoteRefs("123456789abc", "2.0.0", "1234567"),
                galaxy_release.GalaxyRole("7654321", ("1.0.0",)),
            ),
        }

        def refs(role_dir):
            return states[role_dir.name][0]

        def lookup(role):
            return states[role][1]

        importer = mock.Mock(side_effect=AssertionError("plan imported"))
        result, output, errors, _ = self.run_main(
            root, ["plan"], refs, lookup, importer=importer
        )
        self.assertEqual(result, 0)
        self.assertEqual(
            output.splitlines(),
            [
                "alpha: current main=abcdef0 tag=1.0.0 galaxy=abcdef0 version=1.0.0",
                "zulu: behind main=1234567 tag=2.0.0 galaxy=7654321 "
                "version=1.0.0 main differs from 2.0.0 tag 2.0.0 not on Galaxy",
            ],
        )
        self.assertEqual(errors, "")

    def test_plan_offline_prints_unknown_and_exits_zero(self):
        root = self.make_root("offline")

        def fail(_value):
            raise galaxy_release.LookupFailed("offline")

        result, output, errors, _ = self.run_main(root, ["plan"], fail, fail)
        self.assertEqual(result, 0)
        self.assertIn("offline", output)
        self.assertIn("unknown", output)
        self.assertEqual(errors, "")

    def test_plan_notes_main_differs_from_tag(self):
        root = self.make_root("ludus_docker")
        refs = lambda role_dir: galaxy_release.RemoteRefs(
            "abcdef0", "10.20.30", "1234567"
        )
        lookup = lambda role: galaxy_release.GalaxyRole("abcdef0", ("1.0.0",))
        result, output, _errors, _ = self.run_main(
            root, ["plan", "ludus_docker"], refs, lookup
        )
        self.assertEqual(result, 0)
        self.assertIn("tag=10.20.30", output)
        self.assertIn("main differs from 10.20.30", output)

    def test_plan_notes_tag_missing_from_galaxy(self):
        root = self.make_root("ludus_docker")
        refs = lambda role_dir: galaxy_release.RemoteRefs(
            "abcdef0", "10.20.30", "abcdef0"
        )
        lookup = lambda role: galaxy_release.GalaxyRole("abcdef0", ("1.0.0",))
        result, output, _errors, _ = self.run_main(
            root, ["plan", "ludus_docker"], refs, lookup
        )
        self.assertEqual(result, 0)
        self.assertIn("behind", output)
        self.assertIn("tag 10.20.30 not on Galaxy", output)

    def test_import_first_import(self):
        root = self.make_root("new_role")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        calls = {"lookup": 0}

        def lookup(role):
            calls["lookup"] += 1
            return (
                None
                if calls["lookup"] == 1
                else galaxy_release.GalaxyRole("abcdef0123", ("1.0.0",))
            )

        importer = mock.Mock(return_value=(0, "submitted"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "new_role"], refs, lookup, importer
        )
        self.assertEqual(result, 0)
        importer.assert_called_once_with("new_role")
        self.assertIn("new_role: imported abcdef0 versions 1.0.0", output)

    def test_import_update(self):
        root = self.make_root("changed")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        calls = {"lookup": 0}

        def lookup(role):
            calls["lookup"] += 1
            return galaxy_release.GalaxyRole(
                "oldcommit" if calls["lookup"] == 1 else "abcdef0123",
                ("2.0.0",),
            )

        importer = mock.Mock(return_value=(0, "submitted"))
        result, _output, _errors, _ = self.run_main(
            root, ["import", "changed"], refs, lookup, importer
        )
        self.assertEqual(result, 0)
        importer.assert_called_once_with("changed")

    def test_import_reimports_same_commit_when_new_tag_is_missing(self):
        root = self.make_root("retagged")
        refs = lambda role_dir: galaxy_release.RemoteRefs(
            "abcdef0123", "1.1.0", "abcdef0123"
        )
        calls = {"lookup": 0}

        def lookup(role):
            calls["lookup"] += 1
            versions = ("1.0.0",) if calls["lookup"] == 1 else ("1.1.0", "1.0.0")
            return galaxy_release.GalaxyRole("abcdef0123", versions)

        importer = mock.Mock(return_value=(0, "submitted"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "retagged"], refs, lookup, importer
        )
        self.assertEqual(result, 0)
        importer.assert_called_once_with("retagged")
        self.assertIn("retagged: imported abcdef0 versions 1.1.0, 1.0.0", output)

    def test_import_reports_failed_when_galaxy_commit_differs_after_import(self):
        root = self.make_root("changed")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        calls = {"lookup": 0}

        def lookup(role):
            calls["lookup"] += 1
            return galaxy_release.GalaxyRole(
                "oldcommit" if calls["lookup"] == 1 else "fedcba9876",
                ("2.0.0",),
            )

        importer = mock.Mock(return_value=(0, "importer output\n"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "changed"], refs, lookup, importer
        )
        self.assertEqual(result, 1)
        self.assertIn("changed: FAILED: Galaxy has fedcba9, main is abcdef0", output)
        self.assertIn("importer output", output)

    def test_import_reports_failed_when_galaxy_has_no_role_after_import(self):
        root = self.make_root("new_role")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        calls = {"lookup": 0}

        def lookup(role):
            calls["lookup"] += 1
            return (
                galaxy_release.GalaxyRole("oldcommit", ("1.0.0",))
                if calls["lookup"] == 1
                else None
            )

        importer = mock.Mock(return_value=(0, "importer output\n"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "new_role"], refs, lookup, importer
        )
        self.assertEqual(result, 1)
        self.assertIn(
            "new_role: FAILED: Galaxy has no such role, main is abcdef0",
            output,
        )
        self.assertIn("importer output", output)

    def test_import_replay_skips_current_role(self):
        root = self.make_root("current")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        lookup = lambda role: galaxy_release.GalaxyRole("abcdef0123", ("1.0.0",))
        importer = mock.Mock(side_effect=AssertionError("replayed import"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "current"], refs, lookup, importer
        )
        self.assertEqual(result, 0)
        self.assertIn("skipped", output)

    def test_import_missing_credentials_reports_galaxy_error(self):
        root = self.make_root("needs_token")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        lookup = lambda role: None
        importer = mock.Mock(return_value=(1, "Invalid token"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "needs_token"], refs, lookup, importer
        )
        self.assertEqual(result, 1)
        self.assertIn("FAILED", output)
        self.assertIn("Invalid token", output)

    def test_import_escapes_non_ascii_importer_diagnostic(self):
        root = self.make_root("needs_token")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        lookup = lambda role: None
        importer = mock.Mock(return_value=(1, "Invalid token: caf\u00e9"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "needs_token"], refs, lookup, importer
        )
        self.assertEqual(result, 1)
        self.assertIn(r"Invalid token: caf\xe9", output)
        output.encode("ascii")

    def test_import_partial_failure_continues(self):
        root = self.make_root("first", "second", "third")
        refs = lambda role_dir: galaxy_release.RemoteRefs("abcdef0123", None, None)
        lookup_calls = {}

        def lookup(role):
            lookup_calls[role] = lookup_calls.get(role, 0) + 1
            commit = "oldcommit" if lookup_calls[role] == 1 else "abcdef0123"
            return galaxy_release.GalaxyRole(commit, ("1.0.0",))

        importer = mock.Mock(side_effect=[(0, ""), (1, "failure"), (0, "")])
        result, output, _errors, _ = self.run_main(
            root, ["import", "first", "second", "third"], refs, lookup, importer
        )
        self.assertEqual(result, 1)
        self.assertEqual(
            importer.call_args_list,
            [mock.call("first"), mock.call("second"), mock.call("third")],
        )
        self.assertIn("first: imported", output)
        self.assertIn("second: FAILED", output)
        self.assertIn("third: imported", output)

    def test_import_proceeds_when_state_unknown(self):
        root = self.make_root("unknown")

        def refs(role_dir):
            raise galaxy_release.LookupFailed("offline")

        def lookup(role):
            raise galaxy_release.LookupFailed("offline")

        importer = mock.Mock(return_value=(0, "submitted"))
        result, output, _errors, _ = self.run_main(
            root, ["import", "unknown"], refs, lookup, importer
        )
        self.assertEqual(result, 0)
        importer.assert_called_once_with("unknown")
        self.assertEqual(output, "unknown: submitted; Galaxy state unknown\n")

    def test_import_unknown_role_exits_2_without_importing(self):
        root = self.make_root("known")
        importer = mock.Mock(return_value=(0, ""))
        result, output, errors, _ = self.run_main(
            root, ["import", "missing"], lambda path: None, lambda role: None, importer
        )
        self.assertEqual(result, 2)
        self.assertEqual(output, "")
        self.assertIn("unknown role: missing", errors)
        importer.assert_not_called()

    def test_import_requires_a_role(self):
        with self.assertRaises(SystemExit) as raised:
            galaxy_release.main(["import"])
        self.assertEqual(raised.exception.code, 2)

    def test_run_import_command_has_no_token(self):
        completed = mock.Mock(returncode=0, stdout="ok\n", stderr="")
        with mock.patch.object(
            galaxy_release.subprocess, "run", return_value=completed
        ) as run:
            result = galaxy_release.run_import("ludus_docker")
        self.assertEqual(result, (0, "ok\n"))
        command = run.call_args.args[0]
        self.assertEqual(command[1:], ["role", "import", "dotknewt", "ludus_docker"])
        self.assertEqual(Path(command[0]).name, "ansible-galaxy")

    def test_run_import_uses_executable_beside_interpreter(self):
        completed = mock.Mock(returncode=0, stdout="", stderr="")
        with (
            mock.patch.object(galaxy_release.Path, "exists", return_value=True),
            mock.patch.object(
                galaxy_release.subprocess, "run", return_value=completed
            ) as run,
        ):
            galaxy_release.run_import("ludus_docker")
        self.assertEqual(
            run.call_args.args[0][0],
            str(Path(sys.executable).with_name("ansible-galaxy")),
        )

    def test_run_import_falls_back_to_path(self):
        completed = mock.Mock(returncode=0, stdout="", stderr="")
        with (
            mock.patch.object(galaxy_release.Path, "exists", return_value=False),
            mock.patch.object(
                galaxy_release.subprocess, "run", return_value=completed
            ) as run,
        ):
            galaxy_release.run_import("ludus_docker")
        self.assertEqual(run.call_args.args[0][0], "ansible-galaxy")

    def test_run_import_missing_executable(self):
        with mock.patch.object(
            galaxy_release.subprocess,
            "run",
            side_effect=FileNotFoundError,
        ):
            self.assertEqual(
                galaxy_release.run_import("ludus_docker"),
                (127, "ansible-galaxy not found"),
            )

    def test_run_import_reports_os_error(self):
        with mock.patch.object(
            galaxy_release.subprocess,
            "run",
            side_effect=PermissionError("permission denied"),
        ):
            self.assertEqual(
                galaxy_release.run_import("ludus_docker"),
                (1, "ansible-galaxy failed: permission denied"),
            )

    def test_run_import_reports_timeout_and_uses_six_hundred_seconds(self):
        timeout = subprocess.TimeoutExpired("ansible-galaxy", 600)
        with mock.patch.object(
            galaxy_release.subprocess, "run", side_effect=timeout
        ) as run:
            result = galaxy_release.run_import("ludus_docker")
        self.assertEqual(
            result,
            (
                124,
                "ansible-galaxy timed out after 600s; "
                "the import may still complete on Galaxy",
            ),
        )
        self.assertEqual(run.call_args.kwargs["timeout"], 600)

    def test_import_reports_missing_roles_directory(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: root.rmdir())
        result, output, errors, _ = self.run_main(
            root, ["plan"], lambda path: None, lambda role: None
        )
        self.assertEqual(result, 2)
        self.assertEqual(output, "")
        self.assertEqual(len(errors.splitlines()), 1)
        self.assertIn("ansible/roles", errors)


if __name__ == "__main__":
    unittest.main()
