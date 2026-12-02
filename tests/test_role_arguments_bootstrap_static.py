"""Temporary checks deleted once the role repositories are pushed."""

import re
import unittest

from rolelib import argument_options, role_defaults, role_dirs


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


def bootstrap_defaults_problems(options, defaults):
    problems = []
    computed_names = computed_default_names(defaults)
    for name in sorted(defaults):
        if name not in options:
            problems.append(f"{name}: default is not an argument option")
            continue
        option = options[name]
        if not isinstance(option, dict):
            problems.append(f"{name}: argument option is not a mapping")
            continue
        computed = name in computed_names
        if option.get("required") is True:
            if computed:
                problems.append(f"{name}: computed defaults must be optional")
            continue
        if "default" not in option:
            if not computed:
                problems.append(f"{name}: option has no default")
        elif computed:
            problems.append(f"{name}: computed default must not be in the spec")
        elif not strict_values_match(option["default"], defaults[name]):
            problems.append(f"{name}: default differs from the argument spec")
    return problems


class BootstrapArgumentRuleUnitTests(unittest.TestCase):
    def test_bootstrap_rule_accepts_and_rejects_data(self):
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
            bootstrap_defaults_problems(options, {"ludus_example_enabled": True}),
            [],
        )
        self.assertTrue(
            bootstrap_defaults_problems(options, {"ludus_example_enabled": 1})
        )
        nested_options = {
            "ludus_example_nested": {
                "type": "dict",
                "required": False,
                "default": {"items": [True], "mapping": {"enabled": True}},
                "description": "Nested example value.",
            }
        }
        self.assertTrue(
            bootstrap_defaults_problems(
                nested_options,
                {"ludus_example_nested": {"items": [1], "mapping": {"enabled": 1}}},
            )
        )
        problems = bootstrap_defaults_problems(
            options,
            {
                "ludus_example_enabled": False,
                "ludus_example_required": "provided",
                "unexpected": "value",
            },
        )
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("default differs" in problem for problem in problems))
        self.assertTrue(
            any("not an argument option" in problem for problem in problems)
        )

    def test_bootstrap_rule_exempts_computed_defaults(self):
        computed = "{{ query('ansible.builtin.fileglob', pattern) }}"
        options = {
            "computed": {
                "type": "list",
                "required": False,
                "description": "Computed values.",
            }
        }
        self.assertEqual(
            bootstrap_defaults_problems(options, {"computed": computed}),
            [],
        )
        self.assertTrue(
            any(
                "computed default must not be in the spec" in problem
                for problem in bootstrap_defaults_problems(
                    {
                        **options,
                        "computed": {**options["computed"], "default": computed},
                    },
                    {"computed": computed},
                )
            )
        )
        plain_reference = "{{ other_var }}/x"
        self.assertEqual(
            bootstrap_defaults_problems(
                {
                    "plain_reference": {
                        "type": "str",
                        "required": False,
                        "default": plain_reference,
                        "description": "Referenced value.",
                    }
                },
                {"plain_reference": plain_reference},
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
        problems = bootstrap_defaults_problems(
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


class RoleArgumentsBootstrapStaticTests(unittest.TestCase):
    def test_defaults_are_argument_options(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    bootstrap_defaults_problems(
                        argument_options(role),
                        role_defaults(role),
                    ),
                    [],
                    "fix meta/argument_specs.yml",
                )


if __name__ == "__main__":
    unittest.main()
