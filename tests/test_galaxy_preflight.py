import contextlib
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import sys

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import galaxy_preflight
from role_readme import render_block


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "ansible" / "roles" / "ludus_docker"


class GalaxyPreflightTests(unittest.TestCase):
    def copy_pilot(self, root):
        roles = root / "ansible" / "roles"
        roles.mkdir(parents=True)
        shutil.copytree(PILOT, roles / "ludus_docker")

    def run_main(self, root, *arguments, which="/usr/bin/ansible-lint", run=None):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch.object(galaxy_preflight, "ROOT", root),
            mock.patch.object(galaxy_preflight.shutil, "which", return_value=which),
            mock.patch.object(
                galaxy_preflight.subprocess,
                "run",
                side_effect=run,
            ),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            status = galaxy_preflight.main(list(arguments))
        return status, stdout.getvalue() + stderr.getvalue()

    def test_layouts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            calls = []

            def record(command, **kwargs):
                playbook = Path(command[-1])
                calls.append((playbook, kwargs["env"]))
                self.assertEqual(
                    True,
                    "{{ playbook_dir | dirname }}" in playbook.read_text(),
                )
                self.assertTrue(
                    (playbook.parent.parent / "tasks" / "main.yml").is_file()
                )
                installed = Path(kwargs["env"]["ANSIBLE_ROLES_PATH"])
                decoy = installed / "dotknewt" / "ludus_docker"
                self.assertTrue(decoy.is_dir())
                self.assertNotEqual(
                    (playbook.parent.parent / "tasks" / "main.yml").read_text(),
                    (decoy / "tasks" / "main.yml").read_text(),
                )
                return subprocess.CompletedProcess(command, 0, "", "")

            status, output = self.run_main(
                root,
                "ludus_docker",
                run=record,
            )

            self.assertEqual(status, 0, output)
            self.assertEqual(len(calls), 4)
            self.assertEqual(
                {playbook.parent.parent.name for playbook, _env in calls},
                {"ludus_docker"},
            )
            self.assertNotEqual(calls[0][0].parts, calls[2][0].parts)

    def test_preflight_errors(self):
        cases = [
            ("traversal", ("../ludus_docker",), None, None),
            ("tools", ("ludus_docker",), None, None),
            ("syntax", ("ludus_docker",), "remove_syntax", None),
            ("metadata", ("ludus_docker",), "bad_metadata", None),
            ("README", ("ludus_docker",), "stale_readme", None),
            ("dependencies", ("ludus_docker",), "missing_dependency", None),
            ("lint", ("ludus_docker",), None, "lint"),
        ]
        for expected, arguments, mutation, lint_result in cases:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    self.copy_pilot(root)
                    role = root / "ansible" / "roles" / "ludus_docker"
                    if mutation == "remove_syntax":
                        (role / "tests" / "syntax.yml").unlink()
                    elif mutation == "bad_metadata":
                        (role / "meta" / "main.yml").write_text("galaxy_info: [")
                    elif mutation == "stale_readme":
                        (role / "README.md").write_text(
                            render_block(role).replace("Install Docker", "Changed")
                        )
                    elif mutation == "missing_dependency":
                        (role / "meta" / "requirements.yml").write_text(
                            "- name: dotknewt.missing\n"
                            "  src: https://github.com/dotknewt/missing\n"
                        )

                    result = (
                        subprocess.CompletedProcess([], 1, "", "lint failed")
                        if lint_result
                        else subprocess.CompletedProcess([], 0, "", "")
                    )
                    status, output = self.run_main(
                        root,
                        *arguments,
                        which=None if expected == "tools" else "/usr/bin/ansible-lint",
                        run=(lambda *args, **kwargs: result),
                    )
                    self.assertNotEqual(status, 0, output)
                    self.assertIn(expected, output)


if __name__ == "__main__":
    unittest.main()
