from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import yaml


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from role_readme import (  # noqa: E402
    BEGIN,
    END,
    render_block,
    replace_block,
)


class RoleReadmeRenderTests(unittest.TestCase):
    def test_render_uses_metadata_role_name_and_renders_sections(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "unrelated-directory-name",
                role_name="ludus_unpublished",
                platforms=[
                    {"name": "Windows", "versions": ["2019", "2025"]},
                    {"name": "Debian", "versions": ["bookworm"]},
                ],
                collections=["community.general"],
                options={
                    "required_value": {
                        "type": "str",
                        "required": True,
                        "description": "A required value.",
                    },
                    "windows_path": {
                        "type": "str",
                        "required": False,
                        "default": r"C:\Tools",
                        "description": "A Windows path.",
                    },
                    "items": {
                        "type": "list",
                        "required": False,
                        "default": ["one", "two"],
                        "description": "A list of items.",
                    },
                },
                dependencies=[
                    {
                        "name": "dotknewt.z_role",
                        "src": "https://github.com/dotknewt/z_role",
                        "version": "release-1",
                    },
                    {
                        "name": "community.other",
                        "src": "https://example.invalid/collection",
                        "version": "1.0.0",
                    },
                    {
                        "name": "dotknewt.a_role",
                        "src": "https://github.com/dotknewt/a_role",
                        "version": "release-2",
                    },
                ],
            )

            block = render_block(role)

            self.assertTrue(block.startswith(BEGIN + "\n"))
            self.assertTrue(block.endswith(END + "\n"))
            self.assertIn(
                "# ludus_unpublished\n\nInstall a test role.\n",
                block,
            )
            self.assertIn(
                "- Windows: 2019, 2025 (also Windows 10 and Windows 11)", block
            )
            self.assertIn("- Debian: bookworm", block)
            self.assertIn("  - name: dotknewt.ludus_unpublished", block)
            self.assertIn(
                "    src: https://github.com/dotknewt/ludus_unpublished", block
            )
            self.assertNotIn(
                "    version:",
                block.split("  - name: dotknewt.ludus_unpublished", 1)[1].split(
                    "  - name:", 1
                )[0],
            )
            self.assertLess(
                block.index("name: dotknewt.a_role"),
                block.index("name: dotknewt.z_role"),
            )
            self.assertIn(
                "    src: https://github.com/dotknewt/a_role\n    version: release-2\n",
                block,
            )
            self.assertIn(
                "    src: https://github.com/dotknewt/z_role\n    version: release-1\n",
                block,
            )
            self.assertNotIn("community.other", block)
            self.assertIn("collections:\n  - name: community.general\n", block)
            self.assertEqual(block.count("community.general"), 1)
            self.assertIn("  required_value:  # required\n", block)
            self.assertIn("  windows_path: C:\\Tools\n", block)
            self.assertIn("| Name | Type | Default | Required | Description |", block)
            self.assertIn(
                "| `windows_path` | str | `C:\\Tools` | no | A Windows path. |",
                block,
            )

    def test_published_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_docker",
                collections=["community.general"],
                dependencies=[
                    {
                        "name": "dotknewt.z_role",
                        "src": "https://github.com/dotknewt/z_role",
                        "version": "release-1",
                    },
                    {
                        "name": "dotknewt.a_role",
                        "src": "https://github.com/dotknewt/a_role",
                    },
                ],
                options={},
            )

            install = (
                render_block(role)
                .split("## Install\n", 1)[1]
                .split("## Range Config\n", 1)[0]
            )
            yaml_examples = [
                yaml.safe_load(example)
                for example in re.findall(r"```yaml\n(.*?)\n```", install, re.DOTALL)
            ]

            self.assertIn("ansible-galaxy role install dotknewt.ludus_docker", install)
            self.assertEqual(len(yaml_examples), 2)
            galaxy, git = yaml_examples
            self.assertEqual(galaxy["roles"][0], {"name": "dotknewt.ludus_docker"})
            self.assertEqual(galaxy["roles"][1:], git["roles"][1:])
            self.assertEqual(
                git["roles"][0],
                {
                    "name": "dotknewt.ludus_docker",
                    "src": "https://github.com/dotknewt/ludus_docker",
                },
            )
            self.assertEqual(galaxy["collections"], git["collections"])

    def test_unpublished_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_unpublished",
                options={},
            )

            install = (
                render_block(role)
                .split("## Install\n", 1)[1]
                .split("## Range Config\n", 1)[0]
            )

            self.assertNotIn("ansible-galaxy role install", install)
            self.assertEqual(
                install,
                "\n```yaml\n"
                "roles:\n"
                "  - name: dotknewt.ludus_unpublished\n"
                "    src: https://github.com/dotknewt/ludus_unpublished\n"
                "```\n\n",
            )

    def test_install_block_has_no_version_for_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_without_version",
                options={},
            )

            block = render_block(role)
            own_entry = block.split("  - name: dotknewt.ludus_without_version", 1)[
                1
            ].split("```", 1)[0]

            self.assertNotIn("version:", own_entry)

    def test_dependency_version_rendered_only_when_declared(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_dependency_versions",
                dependencies=[
                    {
                        "name": "dotknewt.with_version",
                        "src": "https://example.invalid/with-version",
                        "version": "main",
                    },
                    {
                        "name": "dotknewt.without_version",
                        "src": "https://example.invalid/without-version",
                    },
                ],
                options={},
            )

            block = render_block(role)

            self.assertIn("    version: main", block)
            without_version = block.split("  - name: dotknewt.without_version", 1)[
                1
            ].split("```", 1)[0]
            self.assertNotIn("version:", without_version)
            self.assertNotIn("None", block)

    def test_render_rejects_empty_dependency_version(self):
        for version in ("", "  \t"):
            with (
                self.subTest(version=repr(version)),
                tempfile.TemporaryDirectory() as temporary,
            ):
                role = self._write_role(
                    Path(temporary) / "role",
                    role_name="ludus_dependency",
                    dependencies=[
                        {
                            "name": "dotknewt.dep",
                            "src": "https://example.invalid/dep",
                            "version": version,
                        }
                    ],
                    options={},
                )

                with self.assertRaisesRegex(
                    ValueError,
                    "ludus_dependency: dependency dotknewt.dep version "
                    "must be a non-empty string",
                ):
                    render_block(role)

    def test_render_new_style_uses_role_name_for_repository(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory_name = "unrelated-directory"
            role = self._write_role(
                Path(temporary) / directory_name,
                role_name="ludus_new_style",
                platforms=[{"name": "Ubuntu", "versions": ["jammy"]}],
                options={},
            )

            block = render_block(role)

            self.assertIn("src: https://github.com/dotknewt/ludus_new_style", block)
            self.assertNotIn(directory_name, block)

    def test_render_no_options_omits_role_vars_and_uses_sentence(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "different-directory",
                role_name="ludus_no_options",
                options={},
            )

            block = render_block(role)

            range_config = block.split("## Range Config\n", 1)[1].split(
                "## Variables\n", 1
            )[0]
            self.assertIn("roles:\n  - dotknewt.ludus_no_options\n", range_config)
            self.assertNotIn("role_vars:", range_config)
            self.assertIn("This role has no variables.\n", block)
            self.assertNotIn(
                "| Name | Type | Default | Required | Description |", block
            )

    def test_render_computed_default_as_comment_in_order_and_table(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_computed_default",
                options={
                    "first_computed": {
                        "type": "str",
                        "required": False,
                        "description": "Computed first.",
                    },
                    "with_default": {
                        "type": "bool",
                        "required": False,
                        "default": True,
                        "description": "A regular default.",
                    },
                    "last_computed": {
                        "type": "str",
                        "required": False,
                        "description": "Computed last.",
                    },
                },
            )

            block = render_block(role)
            range_config = block.split("## Range Config\n", 1)[1].split(
                "## Variables\n", 1
            )[0]
            self.assertIn(
                "role_vars:\n"
                "  # first_computed:\n"
                "  with_default: true\n"
                "  # last_computed:\n",
                range_config,
            )
            yaml_text = range_config.split("```yaml\n", 1)[1].split("\n```", 1)[0]
            self.assertEqual(
                yaml.safe_load(yaml_text)["role_vars"], {"with_default": True}
            )
            self.assertIn(
                "| `first_computed` | str | `computed` | no | Computed first. |",
                block,
            )
            self.assertIn(
                "| `last_computed` | str | `computed` | no | Computed last. |",
                block,
            )

    def test_render_all_computed_defaults_comments_role_vars(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_only_computed",
                options={
                    "first": {
                        "type": "str",
                        "required": False,
                        "description": "Computed first.",
                    },
                    "second": {
                        "type": "str",
                        "required": False,
                        "description": "Computed second.",
                    },
                },
            )

            block = render_block(role)
            range_config = block.split("## Range Config\n", 1)[1].split(
                "## Variables\n", 1
            )[0]
            self.assertIn(
                "# role_vars:\n  # first:\n  # second:\n",
                range_config,
            )
            self.assertNotIn("\nrole_vars:\n", range_config)
            yaml_text = range_config.split("```yaml\n", 1)[1].split("\n```", 1)[0]
            self.assertEqual(
                yaml.safe_load(yaml_text),
                {"roles": ["dotknewt.ludus_only_computed"]},
            )

    def test_range_config_defaults_round_trip_with_types(self):
        defaults = {
            "string_yes": {
                "type": "str",
                "required": False,
                "default": "yes",
                "description": "A string that resembles a boolean.",
            },
            "string_number": {
                "type": "str",
                "required": False,
                "default": "001",
                "description": "A string that resembles a number.",
            },
            "windows_path": {
                "type": "str",
                "required": False,
                "default": r"C:\Tools",
                "description": "A path.",
            },
            "multiline": {
                "type": "str",
                "required": False,
                "default": "first line\nsecond line",
                "description": "A multiline value.",
            },
            "list_value": {
                "type": "list",
                "required": False,
                "default": ["one", "two|three"],
                "description": "A list.",
            },
            "dict_value": {
                "type": "dict",
                "required": False,
                "default": {
                    "message": "first\nsecond",
                    "enabled": False,
                    "count": 2,
                },
                "description": "A mapping.",
            },
            "required_value": {
                "type": "str",
                "required": True,
                "description": "A required value.",
            },
        }
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_round_trip",
                options=defaults,
            )

            block = render_block(role)
            yaml_text = (
                block.split("## Range Config\n", 1)[1]
                .split("```yaml\n", 1)[1]
                .split("\n```", 1)[0]
            )
            parsed = yaml.safe_load(yaml_text)

            expected = {
                name: option.get("default") for name, option in defaults.items()
            }
            expected["required_value"] = None
            self.assertEqual(parsed["role_vars"], expected)
            self.assertIn(r"`C:\Tools`", block)
            self.assertIn('`["one", "two\\|three"]`', block)
            self.assertIn(
                '`{"message": "first\\nsecond", "enabled": false, "count": 2}`',
                block,
            )
            self.assertIn(
                '| `multiline` | str | `"first line\\nsecond line"` | no | '
                "A multiline value. |",
                block,
            )
            self.assertNotIn("\u2014", block)
            self.assertFalse(any(line.isspace() for line in block.splitlines()))

    def test_table_formats_awkward_string_defaults_as_valid_code_spans(self):
        values = {
            "empty": "",
            "padded": " x ",
            "backtick": "contains ` a backtick",
        }
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_table_defaults",
                options={
                    name: {
                        "type": "str",
                        "required": False,
                        "default": value,
                        "description": "A value.",
                    }
                    for name, value in values.items()
                },
            )

            block = render_block(role)

            self.assertIn('| `empty` | str | `""` | no | A value. |', block)
            self.assertIn('| `padded` | str | `" x "` | no | A value. |', block)
            self.assertIn(
                '| `backtick` | str | `` "contains ` a backtick" `` | no | A value. |',
                block,
            )

    def test_table_required_description_and_option_order(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_table_rules",
                options={
                    "zeta": {
                        "type": "str",
                        "required": True,
                        "description": "Line one\nline two | escaped.",
                    },
                    "alpha": {
                        "type": "bool",
                        "required": False,
                        "default": False,
                        "description": "Second.",
                    },
                },
            )

            block = render_block(role)

            range_config = block.split("## Range Config\n", 1)[1].split(
                "## Variables\n", 1
            )[0]
            self.assertLess(
                range_config.index("  zeta:"), range_config.index("  alpha:")
            )
            self.assertLess(block.index("| `zeta` |"), block.index("| `alpha` |"))
            self.assertIn(
                "| `zeta` | str | - | yes | Line one line two \\| escaped. |",
                block,
            )

    def test_windows_client_clause_handles_single_generation_and_all(self):
        with tempfile.TemporaryDirectory() as temporary:
            windows_10 = self._write_role(
                Path(temporary) / "windows-10-role",
                role_name="ludus_windows_10",
                platforms=[{"name": "Windows", "versions": ["2019"]}],
                options={},
            )
            windows_all = self._write_role(
                Path(temporary) / "windows-all-role",
                role_name="ludus_windows_all",
                platforms=[{"name": "Windows", "versions": ["all"]}],
                options={},
            )

            self.assertIn(
                "- Windows: 2019 (also Windows 10)",
                render_block(windows_10),
            )
            self.assertIn("- Windows: all\n", render_block(windows_all))
            self.assertNotIn("(also", render_block(windows_all))

    def test_collections_are_omitted_when_empty(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_no_collections",
                collections=[],
                options={},
            )

            install = render_block(role).split("## Install\n", 1)[1]

            self.assertNotIn("collections:", install)

    def test_render_rejects_unrenderable_metadata(self):
        cases = [
            (
                "non-ascii role name",
                {"role_name": "ludus_caf\u00e9"},
                "ludus_caf\u00e9: role_name contains non-ASCII text",
            ),
            (
                "non-ascii description",
                {"description": "Install caf\u00e9."},
                "ludus_test: description contains non-ASCII text",
            ),
            (
                "non-ascii platform name",
                {"platforms": [{"name": "W\u00edndows", "versions": ["2019"]}]},
                "ludus_test: platform 0 name contains non-ASCII text",
            ),
            (
                "non-ascii platform version",
                {"platforms": [{"name": "Windows", "versions": ["caf\u00e9"]}]},
                "ludus_test: platform 0 version contains non-ASCII text",
            ),
            (
                "non-ascii option name",
                {
                    "options": {
                        "caf\u00e9": {
                            "type": "str",
                            "default": "value",
                            "description": "Description.",
                        }
                    }
                },
                "ludus_test: option caf\u00e9 name contains non-ASCII text",
            ),
            (
                "non-ascii option description",
                {
                    "options": {
                        "option": {
                            "type": "str",
                            "default": "value",
                            "description": "Caf\u00e9.",
                        }
                    }
                },
                "ludus_test: option option description contains non-ASCII text",
            ),
            (
                "non-ascii option default",
                {
                    "options": {
                        "option": {
                            "type": "str",
                            "default": "caf\u00e9",
                            "description": "Description.",
                        }
                    }
                },
                "ludus_test: option option default contains non-ASCII text",
            ),
            (
                "non-ascii dependency source",
                {
                    "dependencies": [
                        {
                            "name": "dotknewt.dep",
                            "src": "https://example.invalid/caf\u00e9",
                            "version": "release-1",
                        }
                    ]
                },
                "ludus_test: dependency dotknewt.dep src contains non-ASCII text",
            ),
            (
                "non-ascii dependency version",
                {
                    "dependencies": [
                        {
                            "name": "dotknewt.dep",
                            "src": "https://example.invalid/dep",
                            "version": "releas\u00e9-1",
                        }
                    ]
                },
                "ludus_test: dependency dotknewt.dep version contains non-ASCII text",
            ),
            (
                "non-ascii dependency name",
                {
                    "dependencies": [
                        {
                            "name": "dotknewt.d\u00e9p",
                            "src": "https://example.invalid/dep",
                            "version": "release-1",
                        }
                    ]
                },
                "ludus_test: dependency dotknewt.d\u00e9p name contains non-ASCII text",
            ),
            (
                "non-ascii collection",
                {"collections": ["community.caf\u00e9"]},
                "ludus_test: collection 0 name contains non-ASCII text",
            ),
        ]
        for description, changes, expected in cases:
            with self.subTest(description=description):
                with tempfile.TemporaryDirectory() as temporary:
                    role = self._write_role(
                        Path(temporary) / "role",
                        role_name=changes.pop("role_name", "ludus_test"),
                        **changes,
                    )
                    with self.assertRaisesRegex(ValueError, expected):
                        render_block(role)

    def test_render_rejects_missing_or_empty_platforms(self):
        with tempfile.TemporaryDirectory() as temporary:
            for platforms in ([], None):
                with self.subTest(platforms=platforms):
                    role = self._write_role(
                        Path(temporary) / ("role-" + str(platforms)),
                        role_name="ludus_platforms",
                        platforms=platforms,
                        options={},
                        omit_platforms=platforms is None,
                    )
                    with self.assertRaisesRegex(
                        ValueError,
                        "ludus_platforms: platforms must be a non-empty list",
                    ):
                        render_block(role)

    def test_render_rejects_dotknewt_dependencies_without_source_or_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            dependency = {
                "name": "dotknewt.dep",
                "version": "release-1",
            }
            role = self._write_role(
                Path(temporary) / "role",
                role_name="ludus_dependency",
                dependencies=[dependency],
                options={},
            )
            with self.assertRaisesRegex(
                ValueError,
                "ludus_dependency: dependency dotknewt.dep is missing src",
            ):
                render_block(role)

    def test_render_rejects_missing_or_empty_description(self):
        cases = (
            ("", False, "description must be a non-empty string"),
            (None, True, "description must be a string"),
        )
        for description, omit_description, expected in cases:
            with self.subTest(description=description):
                with tempfile.TemporaryDirectory() as temporary:
                    role = self._write_role(
                        Path(temporary) / "role",
                        role_name="ludus_description",
                        description=(
                            description
                            if description is not None
                            else "Install a test role."
                        ),
                        omit_description=omit_description,
                        options={},
                    )
                    with self.assertRaisesRegex(
                        ValueError,
                        f"ludus_description: {expected}",
                    ):
                        render_block(role)

    def test_render_rejects_non_string_metadata_fields(self):
        cases = [
            (
                {"platforms": [{"name": "Windows", "versions": [2019]}]},
                "ludus_types: platform 0 version must be a string",
            ),
            (
                {
                    "options": {
                        "option": {
                            "type": "str",
                            "description": ["not", "a", "string"],
                            "default": "value",
                        }
                    }
                },
                "ludus_types: option option description must be a string",
            ),
        ]
        for changes, expected in cases:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as temporary:
                    role = self._write_role(
                        Path(temporary) / "role",
                        role_name="ludus_types",
                        options=changes.get("options", {}),
                        platforms=changes.get("platforms"),
                    )
                    with self.assertRaisesRegex(ValueError, expected):
                        render_block(role)

    def test_replace_block_rejects_bad_markers(self):
        block = BEGIN + "\ncontent\n" + END + "\n"
        bad_readmes = {
            "missing": "README\n",
            "duplicated": block + block,
            "reordered": END + "\n" + BEGIN + "\n",
            "not-first": "Title\n" + BEGIN + "\n" + END + "\n",
        }
        for name, readme in bad_readmes.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    replace_block(readme, block)

    def test_cli_check_reports_stale_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role-directory",
                role_name="ludus_cli_test",
                options={},
            )
            readme = role / "README.md"
            readme.write_text(render_block(role))
            readme.write_text(
                readme.read_text().replace("Install a test role.", "Changed.")
            )

            result = self._run_cli("--check", str(role))

            self.assertEqual(result.returncode, 1)
            self.assertEqual(
                result.stdout, "ludus_cli_test: README standard block is stale\n"
            )

    def test_cli_write_does_not_insert_missing_markers_or_change_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role-directory",
                role_name="ludus_cli_write",
                options={},
            )
            readme = role / "README.md"
            original = "Hand-written README.\n"
            readme.write_text(original)

            result = self._run_cli("--write", str(role))

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("ludus_cli_write:", result.stderr)
            self.assertEqual(readme.read_text(), original)

    def test_replace_block_updates_stale_block_and_preserves_suffix(self):
        old = BEGIN + "\nold\n" + END + "\n"
        new = BEGIN + "\nnew\n" + END + "\n"
        suffix = "\n## License and attribution\n\nA retained note.\n"

        replaced = replace_block(old + suffix, new)

        self.assertEqual(replaced, new + suffix)

    def test_cli_write_check_and_missing_readme_success_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = self._write_role(
                Path(temporary) / "role-directory",
                role_name="ludus_cli_success",
                options={},
            )
            readme = role / "README.md"
            readme.write_text(BEGIN + "\nold\n" + END + "\n")

            write_result = self._run_cli("--write", str(role))
            first_contents = readme.read_bytes()
            second_write = self._run_cli("--write", str(role))
            check_result = self._run_cli("--check", str(role))

            self.assertEqual(write_result.returncode, 0)
            self.assertEqual(write_result.stdout, "")
            self.assertEqual(write_result.stderr, "")
            self.assertEqual(second_write.returncode, 0)
            self.assertEqual(readme.read_bytes(), first_contents)
            self.assertEqual(check_result.returncode, 0)
            self.assertEqual(check_result.stdout, "")
            self.assertEqual(check_result.stderr, "")

            readme.unlink()
            missing_result = self._run_cli("--write", str(role))
            self.assertNotEqual(missing_result.returncode, 0)
            self.assertIn("ludus_cli_success:", missing_result.stderr)

    def test_cli_continues_after_malformed_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            broken = Path(temporary) / "broken-role"
            (broken / "meta").mkdir(parents=True)
            (broken / "meta" / "main.yml").write_text("galaxy_info: [\n")
            good = self._write_role(
                Path(temporary) / "good-role",
                role_name="ludus_good_role",
                options={},
            )
            (good / "README.md").write_text(
                render_block(good).replace("Install a test role.", "Changed.")
            )

            result = self._run_cli(
                "--check",
                str(broken),
                str(good),
            )

            self.assertEqual(result.returncode, 1)
            lines = result.stdout.splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(lines[0].startswith("broken-role: "))
            self.assertIn("expected the node content", lines[0])
            self.assertEqual(
                lines[1], "ludus_good_role: README standard block is stale"
            )
            self.assertEqual(result.stderr, "")

    @staticmethod
    def _write_role(
        role,
        *,
        role_name,
        platforms=None,
        collections=None,
        options=None,
        dependencies=None,
        description="Install a test role.",
        omit_platforms=False,
        omit_description=False,
    ):
        (role / "meta").mkdir(parents=True)
        meta = {
            "galaxy_info": {
                "role_name": role_name,
            },
            "dependencies": dependencies or [],
            "collections": collections or [],
        }
        if not omit_description:
            meta["galaxy_info"]["description"] = description
        if not omit_platforms:
            meta["galaxy_info"]["platforms"] = (
                [{"name": "Debian", "versions": ["bookworm"]}]
                if platforms is None
                else platforms
            )
        (role / "meta" / "main.yml").write_text(yaml.safe_dump(meta, sort_keys=False))
        (role / "meta" / "argument_specs.yml").write_text(
            yaml.safe_dump(
                {"argument_specs": {"main": {"options": options or {}}}},
                sort_keys=False,
            )
        )
        return role

    @staticmethod
    def _run_cli(*args):
        return subprocess.run(
            [sys.executable, str(TOOLS / "role_readme.py"), *args],
            text=True,
            capture_output=True,
        )


if __name__ == "__main__":
    unittest.main()
