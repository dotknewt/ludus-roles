import json
import re
import unittest

import jsonschema
import yaml

from rolelib import (
    FUNCTION_TAGS,
    OS_TAGS,
    ROOT,
    _role_include_names,
    _walk_yaml,
    all_role_dirs,
    declared_role_requirements,
    galaxy_info,
    role_dirs,
    role_meta,
    used_collections,
)

EXPECTED_ROLES = {
    "ludus_atomic_red_team",
    "ludus_gitlab_ce",
    "ludus_gitlab_runner",
    "ludus_docker",
    "ludus_k3s_bootstrap",
    "ludus_logging_linux",
    "ludus_splunk_server",
    "ludus_bridge_promisq",
    "ludus_malcolm",
    "ludus_minikube",
    "ludus_remnux",
    "ludus_sysmon",
    "ludus_rearm_windows",
    "ludus_splunk_container_logs",
    "ludus_splunk_forwarder",
    "ludus_logging_gpo",
    "ludus_sysinternals",
}

EXPECTED_GALAXY_INFO_KEYS = [
    "role_name",
    "author",
    "description",
    "license",
    "min_ansible_version",
    "platforms",
    "galaxy_tags",
]
ALLOWED_PLATFORMS = {"Debian", "Ubuntu", "Windows"}
TAG_PATTERN = re.compile(r"^[a-z0-9]+$")
SCHEMA = json.loads(
    (ROOT / "tests" / "fixtures" / "ansible-lint-meta.schema.json").read_text()
)


def description_problems(description):
    if not isinstance(description, str) or not description:
        return ["description must be a non-empty string"]

    problems = []
    if "\n" in description or "\r" in description:
        problems.append("description must not contain a line break")
    if not description.endswith("."):
        problems.append("description must end with a period")
    if "ansible role" in description.lower():
        problems.append("description must not contain 'ansible role'")
    if re.search(r"[.!?]\s", description):
        problems.append("description must contain one sentence")
    return problems


def platforms_problems(platforms):
    if not isinstance(platforms, list) or not platforms:
        return ["platforms must be a non-empty list"]

    problems = []
    for index, platform in enumerate(platforms):
        if not isinstance(platform, dict):
            problems.append(f"platform {index} must be a mapping")
            continue
        name = platform.get("name")
        versions = platform.get("versions")
        if name is None:
            problems.append(f"platform {index} must define a name")
        elif not isinstance(name, str) or name not in ALLOWED_PLATFORMS:
            problems.append(f"platform {index} has unsupported name {name!r}")
        if (
            not isinstance(versions, list)
            or not versions
            or any(not isinstance(version, str) or not version for version in versions)
        ):
            problems.append(f"platform {index} must have non-empty versions")
        if (
            isinstance(name, str)
            and name in {"Debian", "Ubuntu"}
            and isinstance(versions, list)
        ):
            if "all" in versions:
                problems.append(f"platform {index} must not use all for {name}")
    return problems


def galaxy_tags_problems(tags):
    if not isinstance(tags, list):
        return ["galaxy_tags must be a list"]
    problems = []
    if len(tags) < 5:
        problems.append("galaxy_tags must contain at least five tags")
    if any(
        not isinstance(tag, str) or TAG_PATTERN.fullmatch(tag) is None for tag in tags
    ):
        problems.append(
            "every galaxy tag must contain lowercase letters and digits only"
        )
        return problems
    if len(tags) != len(set(tags)):
        problems.append("galaxy_tags must not contain duplicates")
    if tags[-2:] != ["ludus", "lab"]:
        problems.append("galaxy_tags must end with ludus and lab")
    if problems and not tags:
        return problems

    body = tags[:-2]
    os_count = 0
    while os_count < len(body) and body[os_count] in OS_TAGS:
        os_count += 1
    if os_count not in {1, 2}:
        problems.append("galaxy_tags must start with one or two OS tags")
    elif os_count == 2 and body[:2] != list(OS_TAGS):
        problems.append("galaxy_tags must order windows before linux")

    remaining = body[os_count:]
    function_start = next(
        (index for index, tag in enumerate(remaining) if tag in FUNCTION_TAGS),
        None,
    )
    if function_start is None or function_start == 0:
        problems.append(
            "galaxy_tags must contain subject tags followed by function tags"
        )
    else:
        subject_tags = remaining[:function_start]
        function_tags = remaining[function_start:]
        if any(tag in OS_TAGS for tag in subject_tags):
            problems.append("OS tags must not appear among subject tags")
        if any(tag in FUNCTION_TAGS for tag in subject_tags):
            problems.append("function tags must not appear among subject tags")
        if any(tag in {"ludus", "lab"} for tag in subject_tags):
            problems.append("ludus and lab must be the final tags")
        if any(tag not in FUNCTION_TAGS for tag in function_tags):
            problems.append("subject tags must not appear after function tags")
    return problems


class RoleMetadataStaticTests(unittest.TestCase):
    def test_description_rule_examples(self):
        valid = [
            "Install Docker on Debian hosts.",
            "Configure Windows logging policy.",
            "Install REMnux on Ubuntu 24.04.",
        ]
        invalid = [
            "Install Docker on Debian hosts",
            "Install X. Configure Y.",
            "An Ansible role for Docker.",
            "Install Docker\non Debian hosts.",
        ]
        for description in valid:
            with self.subTest(description=description):
                self.assertEqual(description_problems(description), [])
        for description in invalid:
            with self.subTest(description=description):
                self.assertTrue(description_problems(description))

    def test_platforms_rule_examples(self):
        valid = [
            [{"name": "Debian", "versions": ["bookworm"]}],
            [{"name": "Windows", "versions": ["2022", "2025"]}],
            [{"name": "Windows", "versions": ["all"]}],
        ]
        invalid = [
            [],
            [{"name": "RedHat", "versions": ["9"]}],
            [{"name": "Debian", "versions": []}],
            [{"name": "Debian", "versions": ["all"]}],
            [{"name": "Ubuntu", "versions": ["all"]}],
            [{"name": "Windows", "versions": [""]}],
            [{"versions": ["bookworm"]}],
            None,
            {"name": "Debian", "versions": ["bookworm"]},
        ]
        for platforms in valid:
            with self.subTest(platforms=platforms):
                self.assertEqual(platforms_problems(platforms), [])
        for platforms in invalid:
            with self.subTest(platforms=platforms):
                self.assertTrue(platforms_problems(platforms))

    def test_galaxy_tags_rule_examples(self):
        valid = [
            ["linux", "docker", "containers", "ludus", "lab"],
            ["windows", "linux", "splunk", "logging", "monitoring", "ludus", "lab"],
        ]
        invalid = [
            (
                ["docker", "engine", "containers", "ludus", "lab"],
                "start with one or two OS tags",
            ),
            (
                ["linux", "windows", "docker", "containers", "ludus", "lab"],
                "order windows before linux",
            ),
            (
                ["windows", "linux", "linux", "docker", "containers", "ludus", "lab"],
                "start with one or two OS tags",
            ),
            (
                ["linux", "docker", "windows", "containers", "ludus", "lab"],
                "OS tags must not appear among subject tags",
            ),
            (
                ["linux", "docker", "containers", "networktool", "ludus", "lab"],
                "subject tags must not appear after function tags",
            ),
            (
                ["linux", "docker", "docker", "containers", "ludus", "lab"],
                "must not contain duplicates",
            ),
            (["linux", "containers", "docker", "ludus", "lab"], None),
            (["linux", "docker", "ludus", "lab"], None),
            (["linux", "docker", "containers", "lab", "ludus"], None),
            (["linux", "bad-tag", "containers", "ludus", "lab"], None),
            (
                ["linux", "docker", "containers", "security", "ludus", "lab", "extra"],
                None,
            ),
            (True, "galaxy_tags must be a list"),
            (5, "galaxy_tags must be a list"),
        ]
        for tags in valid:
            with self.subTest(tags=tags):
                self.assertEqual(galaxy_tags_problems(tags), [])
        for tags, expected_problem in invalid:
            with self.subTest(tags=tags):
                problems = galaxy_tags_problems(tags)
                self.assertTrue(problems)
                if expected_problem:
                    self.assertTrue(
                        any(expected_problem in problem for problem in problems),
                        problems,
                    )

    def test_directory_matches_role_name(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(galaxy_info(role)["role_name"], role.name)

    def test_meta_validates_against_schema(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                errors = sorted(
                    jsonschema.Draft7Validator(SCHEMA).iter_errors(role_meta(role)),
                    key=lambda error: list(error.path),
                )
                if errors:
                    path = ".".join(str(part) for part in errors[0].absolute_path)
                    self.fail(f"{path or '<root>'}: {errors[0].message}")

    def test_top_level_keys(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    list(role_meta(role)),
                    ["galaxy_info", "dependencies", "collections"],
                )

    def test_galaxy_info_keys(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                info = galaxy_info(role)
                self.assertEqual(list(info), EXPECTED_GALAXY_INFO_KEYS)
                self.assertEqual(info["role_name"], role.name)
                self.assertEqual(info["author"], "dotknewt")
                self.assertEqual(info["license"], "AGPL-3.0-or-later")
                self.assertEqual(info["min_ansible_version"], "2.16")

    def test_description(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                problems = description_problems(galaxy_info(role).get("description"))
                self.assertEqual(problems, [], "; ".join(problems))

    def test_platforms(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                problems = platforms_problems(galaxy_info(role).get("platforms"))
                self.assertEqual(problems, [], "; ".join(problems))

    def test_galaxy_tags(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                info = galaxy_info(role)
                tags = info.get("galaxy_tags")
                problems = galaxy_tags_problems(tags)
                platforms = info.get("platforms")
                platform_problems = platforms_problems(platforms)
                problems.extend(platform_problems)
                platform_entries = platforms if isinstance(platforms, list) else []
                platform_names = {
                    platform["name"]
                    for platform in platform_entries
                    if (
                        isinstance(platform, dict)
                        and isinstance(platform.get("name"), str)
                    )
                }
                if not platform_problems and isinstance(tags, list):
                    if ("windows" in (tags or [])) != ("Windows" in platform_names):
                        problems.append("windows tag must match Windows platform")
                    if ("linux" in (tags or [])) != bool(
                        platform_names & {"Debian", "Ubuntu"}
                    ):
                        problems.append(
                            "linux tag must match Debian or Ubuntu platform"
                        )
                self.assertEqual(problems, [], "; ".join(problems))

    def test_collections_match_usage(self):
        for role in role_dirs():
            with self.subTest(role=role.name):
                self.assertEqual(
                    role_meta(role).get("collections"), used_collections(role)
                )

    def test_internal_role_refs_are_prefixed(self):
        role_names = {role.name for role in all_role_dirs()}
        for role in role_dirs():
            for name in declared_role_requirements(role):
                with self.subTest(role=role.name, reference=name):
                    if name.split(".", 1)[-1] in role_names:
                        self.assertTrue(name.startswith("dotknewt."), name)
            for task_file in sorted(role.glob("tasks/**/*.yml")) + sorted(
                role.glob("tasks/**/*.yaml")
            ):
                documents = list(yaml.safe_load_all(task_file.read_text()))
                for document in documents:
                    for name in _role_include_names(document):
                        with self.subTest(
                            role=role.name, file=task_file, reference=name
                        ):
                            if name.split(".", 1)[-1] in role_names:
                                self.assertTrue(name.startswith("dotknewt."), name)

    def test_expected_role_set(self):
        self.assertEqual({role.name for role in all_role_dirs()}, EXPECTED_ROLES)

    def test_source_manifest(self):
        # Check structure and types only; values are the owner's to change.
        manifest = yaml.safe_load((ROOT / "source.yml").read_text())
        self.assertIsInstance(manifest, dict)
        self.assertEqual(
            set(manifest),
            {
                "manifest_version",
                "name",
                "description",
                "authors",
                "homepage",
                "license",
            },
        )
        self.assertEqual(manifest["manifest_version"], 1)
        for key in ("name", "description", "homepage", "license"):
            self.assertIsInstance(manifest[key], str, key)
            self.assertTrue(manifest[key].strip(), f"{key} must not be empty")
        self.assertIsInstance(manifest["authors"], list)
        self.assertTrue(manifest["authors"], "authors must not be empty")
        self.assertTrue(
            all(isinstance(a, str) and a.strip() for a in manifest["authors"])
        )


if __name__ == "__main__":
    unittest.main()
