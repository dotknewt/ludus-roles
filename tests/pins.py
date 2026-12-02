"""Checks for role submodule pins and dependency release branches."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

import yaml

from rolelib import (
    declared_role_requirements,
    declared_submodules,
    git_environment,
    role_submodule_initialized,
    uninitialized_roles,
)


_SEMVER = re.compile(r"\A([0-9]+)\.([0-9]+)\.([0-9]+)\Z")
_RELEASE = re.compile(r"\Arelease-([0-9]+)\Z")
_ROLES_DIR = "ansible/roles"


class _GitFailure(Exception):
    """A git command failed while checking a role."""


def _first_error(result: subprocess.CompletedProcess) -> str:
    text = (result.stderr or result.stdout or "").strip()
    return next(iter(text.splitlines()), "git command failed")


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        text=True,
        capture_output=True,
        env=git_environment(),
    )


def _verify_revision(repo: Path, revision: str) -> None:
    result = _run(repo, "rev-parse", "--verify", f"{revision}^{{commit}}")
    if result.returncode:
        raise ValueError(f"invalid revision {revision!r}")


def _tree_entries(
    repo: Path, revision: str, roles_dir: str
) -> dict[str, tuple[str, str]]:
    result = _run(repo, "ls-tree", "-z", f"{revision}:{roles_dir}")
    if result.returncode:
        return {}
    entries = {}
    for line in result.stdout.split("\0"):
        if not line:
            continue
        header, name = line.split("\t", 1)
        mode, _entry_type, object_id = header.split()
        entries[name] = (mode, object_id)
    return entries


def _declared_paths(repo: Path, roles_dir: str) -> dict[str, Path]:
    prefix = roles_dir.rstrip("/") + "/"
    paths = {}
    for submodule_path in declared_submodules(repo):
        if not submodule_path.startswith(prefix):
            continue
        role_name = submodule_path[len(prefix) :]
        if role_name and "/" not in role_name:
            paths[role_name] = repo / submodule_path
    return paths


def _role_names(repo: Path, roles_dir: str) -> set[str]:
    root = repo / roles_dir
    names = (
        {path.name for path in root.iterdir() if path.is_dir()}
        if root.is_dir()
        else set()
    )
    names.update(_declared_paths(repo, roles_dir))
    names.update(
        name
        for name, (mode, _object_id) in _tree_entries(repo, "HEAD", roles_dir).items()
        if mode in {"040000", "160000"}
    )
    return names


def submodule_state(repo: Path, roles_dir: str = _ROLES_DIR) -> dict[str, str]:
    """Return the checkout state of every role directory."""
    declared = _declared_paths(repo, roles_dir)
    gitlinks = {
        name
        for name, (mode, _object_id) in _tree_entries(repo, "HEAD", roles_dir).items()
        if mode == "160000"
    }
    states = {}
    for role_name in sorted(_role_names(repo, roles_dir)):
        path = repo / roles_dir / role_name
        if role_name in declared or role_name in gitlinks:
            states[role_name] = (
                "ok" if role_submodule_initialized(path) else "uninitialized"
            )
        else:
            states[role_name] = "not-a-submodule"
    return states


def _parse_semver(value: str) -> tuple[int, int, int]:
    match = _SEMVER.fullmatch(value)
    if match is None:
        raise ValueError(f"invalid semantic version: {value!r}")
    return tuple(int(part) for part in match.groups())


def _ensure_commit(repo: Path, commit: str) -> None:
    result = _run(repo, "cat-file", "-e", f"{commit}^{{commit}}")
    if result.returncode:
        raise _GitFailure(_first_error(result))


def _tags_at(repo: Path, commit: str) -> list[str]:
    _ensure_commit(repo, commit)
    result = _run(repo, "tag", "--points-at", commit)
    if result.returncode:
        raise _GitFailure(_first_error(result))
    return sorted(result.stdout.splitlines())


def _tag_version(repo: Path, commit: str) -> tuple[str | None, str | None]:
    tags = _tags_at(repo, commit)
    versions = [tag for tag in tags if _SEMVER.fullmatch(tag)]
    if len(versions) == 1:
        tag = versions[0]
        result = _run(repo, "cat-file", "-t", tag)
        if result.returncode:
            return None, _first_error(result)
        if result.stdout.strip() != "tag":
            return None, f"version tag {tag} is not annotated"
        return tag, None
    found = ", ".join(tags) if tags else "<none>"
    return (
        None,
        f"pinned commit must have exactly one bare semantic version tag; found: {found}",
    )


def _base_vendored_version(
    repo: Path, base: str, role_name: str, roles_dir: str
) -> tuple[int, int, int]:
    version_path = f"{roles_dir}/{role_name}/meta/version.yml"
    result = _run(repo, "show", f"{base}:{version_path}")
    if result.returncode:
        listing = _run(repo, "ls-tree", "-r", "--name-only", base, "--", version_path)
        if listing.returncode:
            raise _GitFailure(_first_error(listing))
        if not listing.stdout.strip():
            return (0, 0, 0)
        raise _GitFailure(_first_error(result))
    try:
        document = yaml.safe_load(result.stdout) or {}
        return _parse_semver(document["version"])
    except (KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        raise ValueError(
            f"invalid version for role {role_name} at {base}: {error}"
        ) from error


def _tag_results(
    repo: Path, roles_dir: str
) -> tuple[list[str], dict[str, tuple[str, str]]]:
    problems = []
    versions = {}
    entries = _tree_entries(repo, "HEAD", roles_dir)
    for role_name, (mode, commit) in sorted(entries.items()):
        if mode != "160000":
            continue
        role_path = repo / roles_dir / role_name
        if not role_submodule_initialized(role_path):
            problems.append(f"{role_name}: submodule is not checked out")
            continue
        try:
            version, tag_problem = _tag_version(role_path, commit)
        except _GitFailure as error:
            problems.append(f"{role_name}: {error}")
            continue
        if tag_problem is not None:
            problems.append(f"{role_name}: {tag_problem}")
            continue
        versions[role_name] = (commit, version)
    return problems, versions


def pin_tag_violations(repo: Path, roles_dir: str = _ROLES_DIR) -> list[str]:
    """Return violations of the one bare-semver tag rule."""
    problems, _versions = _tag_results(repo, roles_dir)
    return problems


def pin_violations(
    repo: Path, base: str | None, roles_dir: str = _ROLES_DIR
) -> list[str]:
    """Return tag and version-bump violations for current role pins."""
    if base is not None:
        _verify_revision(repo, base)
    tag_problems, versions = _tag_results(repo, roles_dir)
    if base is None:
        return tag_problems
    base_entries = _tree_entries(repo, base, roles_dir)
    problems = list(tag_problems)
    for role_name, (commit, version) in sorted(versions.items()):
        base_entry = base_entries.get(role_name)
        if base_entry == ("160000", commit):
            continue
        if base_entry is None:
            continue

        base_mode, base_commit = base_entry
        previous = None
        role_path = repo / roles_dir / role_name
        if base_mode == "160000":
            try:
                old_version, old_problem = _tag_version(role_path, base_commit)
            except _GitFailure:
                problems.append(
                    f"{role_name}: base pin {base_commit[:7]} is not available "
                    "in this clone; fetch full history to compare versions"
                )
                continue
            if old_problem is not None:
                problems.append(f"{role_name}: base pin {base_commit} {old_problem}")
                continue
            if old_version is not None:
                previous = _parse_semver(old_version)
        else:
            try:
                previous = _base_vendored_version(repo, base, role_name, roles_dir)
            except _GitFailure as error:
                problems.append(f"{role_name}: {error}")
                continue
        if previous is not None and _parse_semver(version) <= previous:
            problems.append(
                f"{role_name}: pinned version {version} is not greater than "
                f"base version {'.'.join(str(part) for part in previous)}"
            )
    return problems


def _is_shallow(repo: Path) -> bool:
    result = _run(repo, "rev-parse", "--is-shallow-repository")
    return result.returncode == 0 and result.stdout.strip() == "true"


def _has_origin_wildcard_fetch(repo: Path) -> bool:
    result = _run(repo, "config", "--get-all", "remote.origin.fetch")
    if result.returncode:
        return False
    return "+refs/heads/*:refs/remotes/origin/*" in result.stdout.splitlines()


def dependency_branch_results(
    repo: Path, roles_dir: str = _ROLES_DIR
) -> tuple[list[str], list[str]]:
    """Return dependency branch violations and unverifiable results."""
    entries = _tree_entries(repo, "HEAD", roles_dir)
    role_paths = {}
    problems = []
    unverifiable = []
    declared = declared_submodules(repo)
    roles_prefix = roles_dir.rstrip("/") + "/"
    missing_tree = set()
    for submodule_path in declared:
        if not submodule_path.startswith(roles_prefix):
            continue
        role_name = submodule_path[len(roles_prefix) :]
        if not role_name or "/" in role_name or role_name in entries:
            continue
        missing_tree.add(role_name)
        problems.append(
            f"{role_name}: declared in .gitmodules but not present in the tree"
        )
    uninitialized = set(uninitialized_roles(repo, roles_dir))
    for role_name, (mode, _commit) in sorted(entries.items()):
        if mode != "160000":
            continue
        role_path = repo / roles_dir / role_name
        if not role_submodule_initialized(role_path):
            if role_name not in uninitialized:
                uninitialized.add(role_name)
            problems.append(f"{role_name}: submodule is not checked out")
            continue
        role_paths[role_name] = role_path

    checked = set()
    for dependent_name, dependent_path in sorted(role_paths.items()):
        for dependency_name, requirement in declared_role_requirements(
            dependent_path
        ).items():
            if not dependency_name.startswith("dotknewt."):
                continue
            target_name = dependency_name.split(".", 1)[1]
            version = requirement.get("version")
            match = _RELEASE.fullmatch(version or "")
            if match is None:
                problems.append(
                    f"{dependent_name}: {dependency_name} version must match release-<MAJOR>"
                )
                continue
            branch = f"origin/release-{match.group(1)}"
            target_path = role_paths.get(target_name)
            if target_path is None:
                if target_name in missing_tree:
                    continue
                if target_name in uninitialized:
                    continue
                if target_name in entries and entries[target_name][0] != "160000":
                    problems.append(f"{target_name}: is not a submodule")
                else:
                    problems.append(
                        f"{dependency_name}: role submodule {target_name} is missing"
                    )
                continue
            target_commit = entries[target_name][1]
            key = (target_name, branch, target_commit)
            if key in checked:
                continue
            checked.add(key)
            reference = f"refs/remotes/{branch}"
            version_tag, tag_problem = _tag_version(target_path, target_commit)
            if tag_problem is not None:
                problems.append(f"{target_name}: {tag_problem}")
                continue
            pinned_major = int(version_tag.split(".", 1)[0])
            declared_major = int(match.group(1))
            if declared_major > pinned_major:
                problems.append(
                    f"{dependent_name} requires release-{declared_major} "
                    f"of {target_name}, but this source pins {version_tag}"
                )
                continue
            branch_result = _run(
                target_path,
                "rev-parse",
                "--verify",
                "--quiet",
                f"{reference}^{{commit}}",
            )
            if branch_result.returncode:
                if _is_shallow(target_path) or not _has_origin_wildcard_fetch(
                    target_path
                ):
                    unverifiable.append(
                        f"{dependency_name}: cannot verify {branch} in a "
                        "shallow or single-branch clone"
                    )
                else:
                    problems.append(
                        f"{dependency_name}: missing remote-tracking branch {branch}"
                    )
                continue
            contains = _run(
                target_path,
                "merge-base",
                "--is-ancestor",
                target_commit,
                reference,
            )
            if contains.returncode == 1:
                if declared_major == pinned_major:
                    problems.append(
                        f"{dependency_name}: {branch} does not contain pinned commit "
                        f"{target_commit}"
                    )
            elif contains.returncode:
                problems.append(f"{dependency_name}: {_first_error(contains)}")
    return problems, unverifiable


def dependency_branch_violations(repo: Path, roles_dir: str = _ROLES_DIR) -> list[str]:
    """Return dependency branch violations, excluding unverifiable results."""
    problems, _unverifiable = dependency_branch_results(repo, roles_dir)
    return problems
