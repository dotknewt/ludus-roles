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
                self.assertIn("{{ playbook_dir | dirname }}", playbook.read_text())
                self.assertTrue(
                    (playbook.parent.parent / "tasks" / "main.yml").is_file()
                )
                installed = Path(kwargs["env"]["ANSIBLE_ROLES_PATH"])
                decoy = installed / "dotknewt.ludus_docker"
                decoy_tasks = decoy / "tasks"
                decoy_tasks.mkdir(parents=True, exist_ok=True)
                (decoy_tasks / "main.yml").write_text(
                    "- name: decoy\n  ansible.builtin.debug:\n    msg: decoy\n"
                )
                self.assertTrue(decoy.is_dir())
                self.assertNotEqual(
                    (playbook.parent.parent / "tasks" / "main.yml").read_text(),
                    (decoy / "tasks" / "main.yml").read_text(),
                )
                if "--list-tasks" in command:
                    output = f"{playbook.parent.parent} : Update packages\n"
                else:
                    output = ""
                return subprocess.CompletedProcess(command, 0, output, "")

            status, output = self.run_main(
                root,
                "ludus_docker",
                run=record,
            )

            self.assertEqual(status, 0, output)
            self.assertEqual(len(calls), 4)
            self.assertEqual(
                {playbook.parent.parent.name for playbook, _env in calls},
                {"ludus_docker", "dotknewt.ludus_docker"},
            )
            self.assertNotEqual(calls[0][0].parts, calls[2][0].parts)

    def test_source_links_are_rejected_before_role_files_are_read(self):
        for relative in ("README.md", "meta/main.yml", "tests/syntax.yml"):
            for target_kind in ("external", "absolute-internal"):
                with self.subTest(relative=relative, target_kind=target_kind):
                    with tempfile.TemporaryDirectory() as temporary:
                        root = Path(temporary)
                        self.copy_pilot(root)
                        role = root / "ansible" / "roles" / "ludus_docker"
                        source = role / relative
                        target = (
                            Path(temporary) / "outside-target"
                            if target_kind == "external"
                            else role / "files" / "internal-target"
                        )
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(source.read_text())
                        source.unlink()
                        source.symlink_to(target)
                        with mock.patch.object(
                            galaxy_preflight,
                            "role_meta",
                            side_effect=AssertionError("read before source guard"),
                        ):
                            failures = galaxy_preflight.preflight(
                                role,
                                "ludus_docker",
                                executable="ansible-lint",
                                tasks_executable="ansible-playbook",
                            )
                        self.assertTrue(
                            any(failure.startswith("layout:") for failure in failures),
                            failures,
                        )

    def test_relative_link_that_leaves_and_reenters_role_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            role = root / "ansible" / "roles" / "ludus_docker"
            (role / "reentered").symlink_to("../ludus_docker/tasks/main.yml")
            with mock.patch.object(
                galaxy_preflight,
                "role_meta",
                side_effect=AssertionError("read before source guard"),
            ):
                failures = galaxy_preflight.preflight(
                    role,
                    "ludus_docker",
                    executable="ansible-lint",
                    tasks_executable="ansible-playbook",
                )
            self.assertTrue(
                any(failure.startswith("layout:") for failure in failures),
                failures,
            )

    def test_dependency_root_symlink_outside_roles_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            role = root / "ansible" / "roles" / "ludus_docker"
            roles = root / "ansible" / "roles"
            external = root / "external-dep"
            external.mkdir()
            (roles / "dep").symlink_to(external, target_is_directory=True)
            (role / "meta" / "requirements.yml").write_text(
                "- name: dotknewt.dep\n  src: https://github.com/dotknewt/dep\n"
            )
            with mock.patch.object(galaxy_preflight, "ROOT", root):
                failure = galaxy_preflight._check_dependencies(role)
            self.assertIsNotNone(failure)
            self.assertIn("dependencies:", failure)

    def test_dependency_root_self_loop_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            role = root / "ansible" / "roles" / "ludus_docker"
            roles = root / "ansible" / "roles"
            (roles / "dep").symlink_to("dep", target_is_directory=True)
            (role / "meta" / "requirements.yml").write_text(
                "- name: dotknewt.dep\n  src: https://github.com/dotknewt/dep\n"
            )
            with mock.patch.object(galaxy_preflight, "ROOT", root):
                failure = galaxy_preflight._check_dependencies(role)
            self.assertIsNotNone(failure)
            self.assertIn("dependencies:", failure)
            self.assertIn("dotknewt.dep is a symlink loop", failure)

    def test_empty_dependency_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            role = root / "ansible" / "roles" / "ludus_docker"
            dependency = root / "ansible" / "roles" / "dep"
            dependency.mkdir()
            (role / "meta" / "requirements.yml").write_text(
                "- name: dotknewt.dep\n  src: https://github.com/dotknewt/dep\n"
            )
            with mock.patch.object(galaxy_preflight, "ROOT", root):
                failure = galaxy_preflight._check_dependencies(role)
            self.assertIsNotNone(failure)
            self.assertIn("dependencies:", failure)
            self.assertIn("dotknewt.dep is empty", failure)

    def test_selected_role_symlink_loop_has_named_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            role = root / "ansible" / "roles" / "ludus_docker"
            shutil.rmtree(role)
            role.symlink_to("ludus_docker", target_is_directory=True)
            with mock.patch.object(galaxy_preflight, "ROOT", root):
                selected, failures = galaxy_preflight._role_path("ludus_docker")
            self.assertIsNone(selected)
            self.assertEqual(len(failures), 1)
            self.assertIn("role symlink loop", failures[0])

    def test_unsupported_dependency_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_pilot(root)
            role = root / "ansible" / "roles" / "ludus_docker"
            (role / "meta" / "requirements.yml").write_text(
                "- name: external.role\n  src: https://example.invalid/external-role\n"
            )
            with mock.patch.object(galaxy_preflight, "ROOT", root):
                failures = galaxy_preflight.preflight(
                    role,
                    "ludus_docker",
                    executable="ansible-lint",
                    tasks_executable="ansible-playbook",
                )
            self.assertTrue(
                any(failure.startswith("dependencies:") for failure in failures),
                failures,
            )

    def test_successful_task_listing_without_selected_role_tasks_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            layout = Path(temporary)
            role_path = Path("ludus_docker")
            playbook = layout / "roles" / role_path / "tests" / "syntax.yml"
            playbook.parent.mkdir(parents=True)
            playbook.write_text("---\n- hosts: localhost\n")
            with mock.patch.object(
                galaxy_preflight.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    [],
                    0,
                    f"banner mentions {playbook.parent.parent} : not a task\n",
                    "",
                ),
            ):
                failure = galaxy_preflight._list_tasks(
                    layout,
                    role_path,
                    "ansible-playbook",
                    {},
                )
            self.assertIsNotNone(failure)
            self.assertIn("tasks:", failure)

    def test_real_tool_rejects_task_error_in_each_staged_layout(self):
        lint = galaxy_preflight._find_ansible_lint()
        playbook = galaxy_preflight._find_ansible_playbook()
        if lint is None or playbook is None:
            self.skipTest("ansible-lint and ansible-playbook are required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for label, role_path in (
                ("standalone", Path("ludus_docker")),
                ("namespaced", Path("dotknewt.ludus_docker")),
            ):
                with self.subTest(layout=label):
                    layout = root / label
                    staged = layout / "roles" / role_path
                    galaxy_preflight._copy_role(PILOT, staged)
                    (staged / "tasks" / "main.yml").write_text(
                        "- name: deliberate staged task error\n"
                        "  ansible.builtin.this_is_not_a_module:\n"
                    )
                    installed = layout / "installed"
                    decoy = installed / "dotknewt.ludus_docker" / "tasks"
                    decoy.mkdir(parents=True)
                    (decoy / "main.yml").write_text(
                        "- name: valid decoy\n"
                        "  ansible.builtin.debug:\n"
                        "    msg: decoy\n"
                    )
                    environment = galaxy_preflight._isolated_environment(
                        layout, installed
                    )
                    failure = galaxy_preflight._lint_layout(
                        "ludus_docker",
                        layout,
                        role_path,
                        lint,
                        environment,
                    )
                    self.assertIsNotNone(failure)
                    self.assertIn("lint:", failure)
                    self.assertIn("this_is_not_a_module", failure)
                    task_path = staged / "tasks" / "main.yml"
                    self.assertTrue(
                        str(task_path) in failure
                        or str(task_path.relative_to(layout)) in failure,
                        failure,
                    )

    def test_isolated_environment_drops_inherited_ansible_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            run_root = Path(temporary)
            with mock.patch.dict(
                galaxy_preflight.os.environ,
                {
                    "ANSIBLE_LIBRARY": "/caller/library",
                    "ANSIBLE_LOG_PATH": "/caller/ansible.log",
                },
            ):
                environment = galaxy_preflight._isolated_environment(
                    run_root, run_root / "installed"
                )
            self.assertNotIn("ANSIBLE_LIBRARY", environment)
            self.assertNotIn("ANSIBLE_LOG_PATH", environment)
            self.assertEqual(
                environment["ANSIBLE_CONFIG"], str(run_root / "ansible.cfg")
            )

    def test_tool_discovery_rejects_mismatched_executable_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (
                mock.patch.object(galaxy_preflight, "ROOT", root),
                mock.patch.object(
                    galaxy_preflight.shutil,
                    "which",
                    side_effect={
                        "ansible-lint": "/release/bin/ansible-lint",
                        "ansible-playbook": "/system/bin/ansible-playbook",
                    }.get,
                ),
            ):
                self.assertIsNone(galaxy_preflight._find_ansible_lint())
                self.assertIsNone(galaxy_preflight._find_ansible_playbook())

    def test_unpublished_candidate_reaches_preflight_through_main(self):
        output = io.StringIO()
        with (
            mock.patch.object(galaxy_preflight, "ROOT", ROOT),
            mock.patch.object(
                galaxy_preflight,
                "preflight",
                return_value=["metadata: candidate reached preflight"],
            ),
            contextlib.redirect_stdout(output),
        ):
            status = galaxy_preflight.main(["ludus_minikube"])
        self.assertEqual(status, 1)
        self.assertIn("candidate reached preflight", output.getvalue())
        self.assertNotIn("offline publication list", output.getvalue())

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
