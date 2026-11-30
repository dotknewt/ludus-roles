"""Standalone checks for per-role semantic version bumps."""

from pathlib import Path
import re
import subprocess

import yaml


_SEMVER = re.compile(r"\A([0-9]+)\.([0-9]+)\.([0-9]+)\Z")


def parse_semver(s: str) -> tuple[int, int, int]:
    """Parse a digits-only MAJOR.MINOR.PATCH version."""
    if not isinstance(s, str):
        raise ValueError(f"invalid semantic version: {s!r}")
    match = _SEMVER.fullmatch(s)
    if match is None:
        raise ValueError(f"invalid semantic version: {s!r}")
    return tuple(int(part) for part in match.groups())


def _role_names_at(repo: Path, revision: str, roles_dir: str) -> list[str]:
    roles_tree = roles_dir.rstrip("/")
    result = subprocess.run(
        ["git", "ls-tree", "-d", "--name-only", f"{revision}:{roles_tree}"],
        cwd=repo,
        check=True,
        text=True,
        capture_output=True,
    )
    return sorted(result.stdout.splitlines())


def _version_at(repo: Path, revision: str, version_path: str) -> tuple[int, int, int]:
    result = subprocess.run(
        ["git", "show", f"{revision}:{version_path}"],
        cwd=repo,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        return (0, 0, 0)
    document = yaml.safe_load(result.stdout) or {}
    return parse_semver(document["version"])


def changed_roles_without_bump(
    repo: Path,
    base: str,
    head: str = "HEAD",
    roles_dir: str = "ansible/roles",
) -> list[str]:
    """Return existing base roles changed without a strictly greater version."""
    roles_tree = roles_dir.rstrip("/")
    changed = []
    for role_name in _role_names_at(repo, base, roles_tree):
        role_path = f"{roles_tree}/{role_name}"
        diff = subprocess.run(
            ["git", "diff", "--quiet", base, head, "--", role_path],
            cwd=repo,
        )
        if diff.returncode == 0:
            continue
        if diff.returncode != 1:
            raise subprocess.CalledProcessError(diff.returncode, diff.args)
        base_version = _version_at(repo, base, f"{role_path}/meta/version.yml")
        head_version = _version_at(repo, head, f"{role_path}/meta/version.yml")
        if head_version <= base_version:
            changed.append(role_name)
    return changed
