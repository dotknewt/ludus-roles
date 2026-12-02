"""Shared helpers for validating Ludus roles."""

from __future__ import annotations

import configparser
import os
from pathlib import Path
import re
import subprocess
from collections.abc import Iterator
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
GITHUB_BASE = "https://github.com/dotknewt/"
FUNCTION_TAGS = frozenset(
    {
        "logging",
        "monitoring",
        "testing",
        "security",
        "forensics",
        "networking",
        "containers",
        "cicd",
        "licensing",
    }
)
OS_TAGS = ("windows", "linux")
WINDOWS_CLIENTS = {
    "2016": "Windows 10",
    "2019": "Windows 10",
    "2022": "Windows 10",
    "2025": "Windows 11",
}
LEGACY_REPOSITORIES = {
    "atomic_red_team": "ludus_atomic_red_team",
    "linux_gitlab_ce": "ludus_gitlab_ce",
    "linux_gitlab_runner": "ludus_gitlab_runner",
    "linux_install_docker": "ludus_docker",
    "linux_k3s_bootstrap": "ludus_k3s_bootstrap",
    "linux_logging": "ludus_logging_linux",
    "linux_splunk_server": "ludus_splunk_server",
    "ludus_bridge_promisq": "ludus_bridge_promisq",
    "ludus_install_malcolm": "ludus_malcolm",
    "ludus_install_minikube": "ludus_minikube",
    "ludus_install_remnux": "ludus_remnux",
    "ludus_install_sysmon": "ludus_sysmon",
    "ludus_rearm_windows": "ludus_rearm_windows",
    "splunk_container_logs": "ludus_splunk_container_logs",
    "splunk_forwarder": "ludus_splunk_forwarder",
    "windows_logging_policy": "ludus_logging_gpo",
    "windows_sysinternals": "ludus_sysinternals",
}
ROLE_NAME_PATTERN = re.compile(r"^ludus_[a-z0-9]+(_[a-z0-9]+)*$")

_SEMVER_PATTERN = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
_MODULE_KEY_PATTERN = re.compile(
    r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$"
)


def _load_yaml(path: Path, default):
    if not path.is_file():
        return default
    with path.open() as stream:
        return yaml.safe_load(stream)


def role_dirs() -> list[Path]:
    """Return ansible/roles directories, filtered by requested directory names."""
    require_initialized_roles()
    selected = os.environ.get("LUDUS_ROLES_ONLY")
    if selected is None:
        return _all_role_dirs()
    requested = [name.strip() for name in selected.split(",") if name.strip()]
    if not requested:
        raise ValueError("LUDUS_ROLES_ONLY is set but contains no role directory names")
    all_roles = _all_role_dirs()
    available = {path.name for path in all_roles}
    unknown = sorted(set(requested) - available)
    if unknown:
        raise ValueError(
            "LUDUS_ROLES_ONLY names no role directory: " + ", ".join(unknown)
        )
    requested_set = set(requested)
    return [path for path in all_roles if path.name in requested_set]


def all_role_dirs() -> list[Path]:
    """Return every role directory under ansible/roles without filtering."""
    require_initialized_roles()
    return _all_role_dirs()


def _all_role_dirs() -> list[Path]:
    roles = ROOT / "ansible" / "roles"
    return sorted(path for path in roles.iterdir() if path.is_dir())


def declared_submodules(root: Path) -> dict[str, str]:
    path = root / ".gitmodules"
    if not path.is_file():
        return {}
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(path)
    declared = {}
    for section in parser.sections():
        if not section.startswith("submodule ") or not parser.has_option(
            section, "path"
        ):
            continue
        submodule_path = parser.get(section, "path")
        declared[submodule_path] = parser.get(section, "url", fallback="")
    return declared


def role_submodule_initialized(role: Path) -> bool:
    """Return whether a role directory is an initialized submodule worktree."""
    return role.is_dir() and any(role.iterdir()) and (role / ".git").exists()


def uninitialized_roles(
    root: Path | None = None, roles_dir: str = "ansible/roles"
) -> list[str]:
    """Return role submodules whose working trees are not initialized."""
    root = ROOT if root is None else root
    prefix = roles_dir.rstrip("/") + "/"
    uninitialized = []
    for submodule_path in declared_submodules(root):
        if not submodule_path.startswith(prefix):
            continue
        role_name = submodule_path[len(prefix) :]
        if not role_name or "/" in role_name:
            continue
        path = root / submodule_path
        if not role_submodule_initialized(path):
            uninitialized.append(role_name)
    return sorted(uninitialized)


def require_initialized_roles(root: Path | None = None) -> None:
    """Skip role-directory consumers until declared role submodules are ready."""
    if uninitialized_roles(root):
        raise unittest.SkipTest(
            "Role submodules are not checked out. Run: git submodule update --init --recursive"
        )


def role_meta(role: Path) -> dict:
    path = role / "meta" / "main.yml"
    with path.open() as stream:
        document = yaml.safe_load(stream)
    if not isinstance(document, dict):
        raise ValueError(f"{path}: role metadata must be a mapping")
    return document


def galaxy_info(role: Path) -> dict:
    return role_meta(role).get("galaxy_info", {}) or {}


def argument_options(role: Path) -> dict[str, dict]:
    document = _load_yaml(role / "meta" / "argument_specs.yml", {}) or {}
    argument_specs = document.get("argument_specs", {}) or {}
    main = argument_specs.get("main", {}) or {}
    return main.get("options", {}) or {}


def role_defaults(role: Path) -> dict:
    return _load_yaml(role / "defaults" / "main.yml", {}) or {}


def git_environment(*, isolated: bool = False) -> dict[str, str]:
    environment = os.environ.copy()
    if isolated:
        environment["GIT_CONFIG_GLOBAL"] = os.devnull
        environment["GIT_CONFIG_SYSTEM"] = os.devnull
    environment["LC_ALL"] = "C"
    environment["LANGUAGE"] = "C"
    for variable in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        environment.pop(variable, None)
    return environment


def role_version(role: Path) -> str:
    version_path = role / "meta" / "version.yml"
    if version_path.is_file():
        document = _load_yaml(version_path, {}) or {}
        version = document.get("version")
        if not isinstance(version, str):
            raise ValueError(f"invalid role version in {version_path}")
        return version

    environment = git_environment()
    top_level = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=role,
        text=True,
        capture_output=True,
        env=environment,
    )
    role_path = role.resolve()
    if (
        top_level.returncode != 0
        or Path(top_level.stdout.strip()).resolve() != role_path
    ):
        raise ValueError(f"directory {role_path} is not its own git work tree")

    result = subprocess.run(
        ["git", "tag", "--points-at", "HEAD"],
        cwd=role,
        text=True,
        capture_output=True,
        env=environment,
    )
    if result.returncode != 0:
        raise ValueError(f"could not read role tags at {role}")
    versions = [
        tag for tag in result.stdout.splitlines() if _SEMVER_PATTERN.fullmatch(tag)
    ]
    if len(versions) != 1:
        raise ValueError(f"expected one bare semantic version tag at HEAD in {role}")
    return versions[0]


def repository_name(role_name: str) -> str:
    return LEGACY_REPOSITORIES.get(role_name, role_name)


def repository_url(role_name: str) -> str:
    return GITHUB_BASE + repository_name(role_name)


def _yaml_documents(path: Path) -> Iterator[object]:
    with path.open() as stream:
        yield from yaml.safe_load_all(stream)


def _task_handler_yaml_files(role: Path) -> Iterator[Path]:
    for directory in (role / "tasks", role / "handlers"):
        if directory.is_dir():
            yield from sorted(
                path
                for path in directory.rglob("*")
                if path.is_file() and path.suffix in {".yml", ".yaml"}
            )


def used_collections(role: Path) -> list[str]:
    collections = set()
    for path in _task_handler_yaml_files(role):
        for document in _yaml_documents(path):
            for mapping in _walk_yaml(document):
                for key in mapping:
                    if not isinstance(key, str) or not _MODULE_KEY_PATTERN.fullmatch(
                        key
                    ):
                        continue
                    namespace, collection, _module = key.split(".")
                    name = f"{namespace}.{collection}"
                    if name not in {"ansible.builtin", "ansible.legacy"}:
                        collections.add(name)
    return sorted(collections)


def _walk_yaml(node) -> Iterator[dict]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk_yaml(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_yaml(value)


def _role_include_names(node) -> Iterator[str]:
    for mapping in _walk_yaml(node):
        for key, value in mapping.items():
            if not isinstance(key, str) or not (
                key == "include_role"
                or key == "import_role"
                or key.endswith(".include_role")
                or key.endswith(".import_role")
            ):
                continue
            name = value.get("name") if isinstance(value, dict) else value
            if isinstance(name, str):
                yield name


def included_role_names(role: Path) -> set[str]:
    names = set()
    for directory in (role / "tasks", role / "handlers"):
        if not directory.is_dir():
            continue
        for path in sorted(
            item
            for item in directory.rglob("*")
            if item.is_file() and item.suffix in {".yml", ".yaml"}
        ):
            for document in _yaml_documents(path):
                names.update(_role_include_names(document))
    return names


def declared_role_requirements(role: Path) -> dict[str, dict]:
    requirements = {}
    meta_path = role / "meta" / "main.yml"
    meta = role_meta(role)
    dependencies = meta.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ValueError(f"{meta_path}: dependencies must be a list")

    def add_requirement(
        name: str, kind: str, source, version, source_path: Path
    ) -> None:
        if name in requirements:
            raise ValueError(f"{source_path}: duplicate role requirement {name!r}")
        requirements[name] = {
            "kind": kind,
            "src": source,
            "version": version,
        }

    def optional_string(entry: dict, key: str, source_path: Path):
        if key in entry and not isinstance(entry[key], str):
            raise ValueError(f"{source_path}: {key} must be a string")
        return entry.get(key)

    for dependency in dependencies:
        if isinstance(dependency, str):
            name = dependency
            source = None
            version = None
        elif isinstance(dependency, dict):
            if "role" in dependency:
                name = dependency["role"]
            elif "name" in dependency:
                name = dependency["name"]
            else:
                raise ValueError(f"{meta_path}: dependency has no role or name")
            source = optional_string(dependency, "src", meta_path)
            version = optional_string(dependency, "version", meta_path)
        else:
            raise ValueError(f"{meta_path}: dependency must be a string or mapping")
        if not isinstance(name, str):
            raise ValueError(f"{meta_path}: dependency role or name must be a string")
        add_requirement(name, "dependency", source, version, meta_path)

    requirement_path = role / "meta" / "requirements.yml"
    if not requirement_path.is_file():
        return requirements
    entries = _load_yaml(requirement_path, None)
    if not isinstance(entries, list):
        raise ValueError(f"{requirement_path}: requirements must be a list")
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"{requirement_path}: requirement must be a mapping")
        if "name" not in entry:
            raise ValueError(f"{requirement_path}: requirement has no name")
        name = entry["name"]
        if not isinstance(name, str):
            raise ValueError(f"{requirement_path}: requirement name must be a string")
        source = optional_string(entry, "src", requirement_path)
        version = optional_string(entry, "version", requirement_path)
        add_requirement(name, "requirement", source, version, requirement_path)
    return requirements


__all__ = [
    "ROOT",
    "GITHUB_BASE",
    "FUNCTION_TAGS",
    "OS_TAGS",
    "WINDOWS_CLIENTS",
    "LEGACY_REPOSITORIES",
    "ROLE_NAME_PATTERN",
    "role_dirs",
    "all_role_dirs",
    "declared_submodules",
    "role_submodule_initialized",
    "uninitialized_roles",
    "require_initialized_roles",
    "git_environment",
    "role_meta",
    "galaxy_info",
    "argument_options",
    "role_defaults",
    "role_version",
    "repository_name",
    "repository_url",
    "used_collections",
    "included_role_names",
    "declared_role_requirements",
    "_walk_yaml",
    "_role_include_names",
]
