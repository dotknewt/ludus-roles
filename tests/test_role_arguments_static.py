import tempfile
from pathlib import Path
import re
import unittest

import yaml

from rolelib import (
    LEGACY_REPOSITORIES,
    argument_options,
    galaxy_info,
    role_defaults,
    role_dirs,
)


DEFAULTS_FIX = "fix defaults/main.yml to match meta/argument_specs.yml"
SPEC_FIX = "fix meta/argument_specs.yml"
COMPUTED_DEFAULT_PATTERN = re.compile(r"\b(lookup|query|q)\s*\(")


def strict_values_match(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        if len(left) != len(right):
            return False
        unmatched = list(right.items())
        for left_key, left_value in left.items():
            for index, (right_key, right_value) in enumerate(unmatched):
                if strict_values_match(left_key, right_key):
                    if not strict_values_match(left_value, right_value):
                        return False
                    unmatched.pop(index)
                    break
            else:
                return False
        return True
    if isinstance(left, list):
        return len(left) == len(right) and all(
            strict_values_match(left_value, right_value)
            for left_value, right_value in zip(left, right)
        )
    return left == right


def _nested_strings(value):
    if isinstance(value, dict):
        for key, nested in value.items():
            if isinstance(key, str):
                yield key
            yield from _nested_strings(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _nested_strings(nested)
    elif isinstance(value, str):
        yield value


def computed_default_names(defaults):
    computed = {
        name
        for name, value in defaults.items()
        if isinstance(name, str)
        and any(
            COMPUTED_DEFAULT_PATTERN.search(text) for text in _nested_strings(value)
        )
    }
    changed = True
    while changed:
        changed = False
        for name, value in defaults.items():
            if not isinstance(name, str) or name in computed:
                continue
            if any(
                re.search(rf"\b{re.escape(candidate)}\b", text)
                for text in _nested_strings(value)
                for candidate in computed
            ):
                computed.add(name)
                changed = True
    return computed


def argument_spec_document_problems(document):
    if not isinstance(document, dict):
        return ["argument_specs document must be a mapping"]
    if "argument_specs" not in document:
        return ["argument_specs is missing"]
    argument_specs = document["argument_specs"]
    if not isinstance(argument_specs, dict):
        return ["argument_specs must be a mapping"]
    if "main" not in argument_specs:
        return ["argument_specs.main is missing"]
    main = argument_specs["main"]
    if not isinstance(main, dict):
        return ["argument_specs.main must be a mapping"]
    if "options" not in main:
        return ["argument_specs.main.options is missing"]
    if not isinstance(main["options"], dict):
        return ["argument_specs.main.options must be a mapping"]
    return []


def argument_option_problems(options):
    problems = []
    if not isinstance(options, dict):
        return ["argument options must be a mapping"]
    for name, option in options.items():
        if not isinstance(name, str):
            problems.append(f"option name {name!r} is not a string")
            continue
        if not isinstance(option, dict):
            problems.append(f"{name}: option is not a mapping")
            continue
        if not option.get("type"):
            problems.append(f"{name}: missing type")
        if not isinstance(option.get("required"), bool):
            problems.append(f"{name}: required must be a boolean")
        description = option.get("description")
        if not isinstance(description, str) or not description.strip():
            problems.append(f"{name}: description must be non-empty")
        if option.get("required") is True and "default" in option:
            problems.append(f"{name}: required options cannot have a default")
        if option.get("type") == "path":
            problems.append(f"{name}: type path expands on the controller; use str")
        if option.get("elements") == "path":
            problems.append(f"{name}: elements path expands on the controller; use str")
    return problems


def defaults_match_problems(options, defaults):
    problems = []
    computed_names = computed_default_names(defaults)
    expected = {
        name: option["default"]
        for name, option in options.items()
        if isinstance(option, dict) and "default" in option
    }
    for name in sorted(set(defaults) - set(expected)):
        option = options.get(name)
        if (
            isinstance(option, dict)
            and option.get("required") is False
            and "default" not in option
        ):
            if name in computed_names:
                continue
            problems.append(
                f"{name}: optional option has no default; add the default to "
                "meta/argument_specs.yml"
            )
        elif name not in computed_names:
            problems.append(f"{name}: default is not declared; {DEFAULTS_FIX}")
        elif not isinstance(option, dict) or option.get("required") is not False:
            problems.append(f"{name}: computed defaults must be optional; {SPEC_FIX}")
    for name in sorted(set(expected) - set(defaults)):
        problems.append(f"{name}: default is missing; {DEFAULTS_FIX}")
    for name in sorted(set(expected) & set(defaults)):
        if name in computed_names:
            problems.append(
                f"{name}: computed default must not be in the spec; {SPEC_FIX}"
            )
        elif not strict_values_match(defaults[name], expected[name]):
            problems.append(f"{name}: default differs; {DEFAULTS_FIX}")
    for name, option in options.items():
        if (
            isinstance(option, dict)
            and option.get("required") is False
            and "default" not in option
            and name not in defaults
        ):
            problems.append(
                f"{name}: optional option has no default; add the default to "
                "meta/argument_specs.yml"
            )
    return problems


def private_option_problems(options):
    return [
        f"{name}: private options must not be in argument_specs.yml"
        for name in options
        if isinstance(name, str) and name.startswith("_")
    ]


def variable_prefix_problems(role_name, options):
    if role_name in LEGACY_REPOSITORIES:
        return []
    prefix = f"{role_name}_"
    return [
        f"{name}: variable must start with {prefix!r}"
        for name in options
        if not isinstance(name, str) or not name.startswith(prefix)
    ]


class ArgumentRuleUnitTests(unittest.TestCase):
    def test_argument_spec_document_rule_accepts_and_rejects_data(self):
        valid = {"argument_specs": {"main": {"options": {}}}}
        self.assertEqual(argument_spec_document_problems(valid), [])
        invalid = [
            {},
            {"argument_spec": {"main": {"options": {}}}},
            {"argument_specs": {}},
            {"argument_specs": {"main": {"options": None}}},
        ]
        for document in invalid:
            with self.subTest(document=document):
                self.assertTrue(argument_spec_document_problems(document))

    def test_argument_option_rule_accepts_and_rejects_data(self):
        valid = {
            "ludus_example_path": {
                "type": "str",
                "required": False,
                "description": "Path used by the role.",
            }
        }
        self.assertEqual(argument_option_problems(valid), [])

        invalid = {
            "_internal": {
                "required": "no",
                "description": "",
                "default": "value",
            },
            "required_with_default": {
                "type": "str",
                "required": True,
                "default": "value",
                "description": "Invalid required input.",
            },
        }
        problems = argument_option_problems(invalid)
        self.assertTrue(any("missing type" in problem for problem in problems))
        self.assertTrue(
            any("required must be a boolean" in problem for problem in problems)
        )
        self.assertTrue(
            any("description must be non-empty" in problem for problem in problems)
        )
        self.assertTrue(any("cannot have a default" in problem for problem in problems))

        path_options = {
            "managed_path": {
                "type": "path",
                "required": False,
                "description": "Managed-host path.",
            },
            "managed_paths": {
                "type": "list",
                "elements": "path",
                "required": False,
                "description": "Managed-host paths.",
            },
        }
        path_problems = argument_option_problems(path_options)
        self.assertTrue(
            any(
                "managed_path" in problem and "use str" in problem
                for problem in path_problems
            )
        )
        self.assertTrue(
            any(
                "managed_paths" in problem and "use str" in problem
                for problem in path_problems
            )
        )

    def test_defaults_match_rule_accepts_and_rejects_data(self):
        options = {
            "ludus_example_enabled": {
                "type": "bool",
                "required": False,
                "default": True,
                "description": "Whether the example is enabled.",
            },
            "ludus_example_required": {
                "type": "str",
                "required": True,
                "description": "Required example value.",
            },
        }
        self.assertEqual(
            defaults_match_problems(options, {"ludus_example_enabled": True}), []
        )
        self.assertTrue(defaults_match_problems(options, {"ludus_example_enabled": 1}))
        nested_options = {
            "ludus_example_nested": {
                "type": "dict",
                "required": False,
                "default": {"items": [True], "mapping": {"enabled": True}},
                "description": "Nested example value.",
            }
        }
        self.assertTrue(
            defaults_match_problems(
                nested_options,
                {"ludus_example_nested": {"items": [1], "mapping": {"enabled": 1}}},
            )
        )
        problems = defaults_match_problems(
            options,
            {"ludus_example_enabled": False, "unexpected": "value"},
        )
        self.assertEqual(len(problems), 2)
        self.assertTrue(all(DEFAULTS_FIX in problem for problem in problems))

    def test_defaults_match_rule_exempts_computed_defaults(self):
        computed = "{{ lookup('first_found', files) }}"
        options = {
            "computed": {
                "type": "str",
                "required": False,
                "description": "Computed value.",
            }
        }
        self.assertTrue(
            any(
                "computed default must not be in the spec" in problem
                for problem in defaults_match_problems(
                    {
                        **options,
                        "computed": {**options["computed"], "default": computed},
                    },
                    {"computed": computed},
                )
            )
        )
        self.assertEqual(
            defaults_match_problems(options, {"computed": computed}),
            [],
        )
        self.assertTrue(
            any(
                "optional option has no default" in problem
                for problem in defaults_match_problems(options, {})
            )
        )
        plain_reference = "{{ other_var }}/x"
        plain_options = {
            "plain_reference": {
                "type": "str",
                "required": False,
                "default": plain_reference,
                "description": "Referenced value.",
            }
        }
        self.assertEqual(
            defaults_match_problems(
                plain_options, {"plain_reference": plain_reference}
            ),
            [],
        )

    def test_computed_default_names_cover_nested_values_and_references(self):
        defaults = {
            "statement": "{% set v = lookup('env', 'X') %}{{ v }}",
            "braced": "{{ {'a': 1} | combine(lookup('file', f)) }}",
            "nested_list": ["safe", {"key": "{{ lookup('env', 'Y') }}"}],
            "nested_dict": {"value": "query('ansible.builtin.fileglob', pattern)"},
            "chain_a": "{{ chain_b }}/x",
            "chain_b": "{{ chain_c }}/x",
            "chain_c": "{{ lookup('env', 'Z') }}",
            "a": "{{ lookup('env', 'A') }}",
            "a_extra": "{{ a_extra }}/x",
        }

        self.assertEqual(
            computed_default_names(defaults),
            {
                "statement",
                "braced",
                "nested_list",
                "nested_dict",
                "chain_a",
                "chain_b",
                "chain_c",
                "a",
            },
        )

    def test_computed_default_on_required_option_is_a_problem(self):
        problems = defaults_match_problems(
            {
                "required_computed": {
                    "type": "str",
                    "required": True,
                    "description": "Required value.",
                }
            },
            {"required_computed": "{{ lookup('env', 'X') }}"},
        )
        self.assertTrue(
            any("computed defaults must be optional" in problem for problem in problems)
        )

    def test_optional_noncomputed_default_reports_spec_fix(self):
        problems = defaults_match_problems(
            {
                "plain": {
                    "type": "str",
                    "required": False,
                    "description": "Plain value.",
                }
            },
            {"plain": "{{ other_var }}/x"},
        )
        self.assertIn(
            "plain: optional option has no default; add the default to "
            "meta/argument_specs.yml",
            problems,
        )

    def test_private_option_rule_accepts_and_rejects_data(self):
        self.assertEqual(
            private_option_problems({"ludus_example_value": {}}),
            [],
        )
        self.assertEqual(
            private_option_problems({"_ludus_internal": {}}),
            ["_ludus_internal: private options must not be in argument_specs.yml"],
        )

    def test_prefix_rule_uses_metadata_name_and_legacy_exemption(self):
        with tempfile.TemporaryDirectory() as temporary:
            role = Path(temporary) / "directory-name"
            (role / "meta").mkdir(parents=True)
            (role / "meta" / "main.yml").write_text(
                yaml.safe_dump({"galaxy_info": {"role_name": "ludus_logging_linux"}})
            )
            role_name = galaxy_info(role)["role_name"]
            self.assertEqual(
                variable_prefix_problems(
                    role_name,
                    {"ludus_logging_linux_path": {}},
                ),
                [],
            )
            self.assertTrue(
                variable_prefix_problems(
                    role_name,
                    {"linux_logging_path": {}},
                )
            )
            self.assertTrue(
                variable_prefix_problems(
                    role_name,
                    {"ludus_logging_path": {}},
                )
            )

        self.assertEqual(
            variable_prefix_problems(
                "atomic_red_team",
                {"legacy_name": {}},
            ),
            [],
        )


class RoleArgumentsStaticTests(unittest.TestCase):
    def test_spec_exists_and_shape(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                spec_path = role / "meta" / "argument_specs.yml"
                self.assertTrue(
                    spec_path.is_file(),
                    "meta/argument_specs.yml is missing",
                )
                document = yaml.safe_load(spec_path.read_text())
                self.assertEqual(
                    argument_spec_document_problems(document),
                    [],
                    SPEC_FIX,
                )
                self.assertEqual(
                    argument_option_problems(argument_options(role)),
                    [],
                    SPEC_FIX,
                )

    def test_defaults_match_spec(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    defaults_match_problems(
                        argument_options(role),
                        role_defaults(role),
                    ),
                    [],
                    DEFAULTS_FIX,
                )

    def test_no_private_options(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    private_option_problems(argument_options(role)),
                    [],
                    SPEC_FIX,
                )

    def test_new_role_variable_prefix(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                info = galaxy_info(role)
                self.assertIn(
                    "role_name",
                    info,
                    "meta/main.yml galaxy_info.role_name is missing",
                )
                role_name = info["role_name"]
                self.assertEqual(
                    variable_prefix_problems(role_name, argument_options(role)),
                    [],
                    SPEC_FIX,
                )


if __name__ == "__main__":
    unittest.main()
