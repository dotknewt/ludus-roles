"""Checks for role submodule pins."""

from __future__ import annotations

from pathlib import Path
import subprocess

from rolelib import (
    declared_submodules,
    git_environment,
    role_submodule_initialized,
)


_ROLES_DIR = "ansible/roles"


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        text=True,
        capture_output=True,
        env=git_environment(),
    )


def _tree_entries(
    repo: Path, revision: str, roles_dir: str, *, error_on_failure: bool = False
) -> dict[str, tuple[str, str]]:
    result = _run(repo, "ls-tree", "-z", f"{revision}:{roles_dir}")
    if result.returncode:
        detail = (result.stderr or result.stdout or "").strip()
        detail = next(iter(detail.splitlines()), "git ls-tree failed")
        if error_on_failure:
            raise RuntimeError(f"git ls-tree failed: {detail}")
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


def pin_violations(
    repo: Path, roles_dir: str = _ROLES_DIR
) -> tuple[list[str], list[str]]:
    """Return role pins outside origin/main and checks that could not run."""
    violations = []
    skipped = []
    declared = _declared_paths(repo, roles_dir)
    try:
        entries = _tree_entries(repo, "HEAD", roles_dir, error_on_failure=True)
    except RuntimeError:
        if not declared:
            raise
        return [
            f"{role_name}: declared in .gitmodules but not present in the tree"
            for role_name in sorted(declared)
        ], skipped
    gitlinks = {
        role_name for role_name, (mode, _commit) in entries.items() if mode == "160000"
    }
    for role_name in sorted(set(declared) - gitlinks):
        violations.append(
            f"{role_name}: declared in .gitmodules but not present in the tree"
        )
    for role_name, (mode, commit) in sorted(entries.items()):
        if mode != "160000":
            continue
        role_path = repo / roles_dir / role_name
        if not role_submodule_initialized(role_path):
            violations.append(f"{role_name}: submodule is not checked out")
            continue
        reference = "refs/remotes/origin/main"
        available = _run(
            role_path,
            "rev-parse",
            "--verify",
            "--quiet",
            f"{reference}^{{commit}}",
        )
        if available.returncode:
            skipped.append(f"{role_name}: origin/main not available; fetch the role")
            continue
        contains = _run(
            role_path,
            "merge-base",
            "--is-ancestor",
            commit,
            reference,
        )
        if contains.returncode == 1:
            violations.append(
                f"{role_name}: pin {commit[:7]} is not on origin/main; "
                "fetch the role if origin/main is stale"
            )
        elif contains.returncode:
            detail = (contains.stderr or contains.stdout or "").strip()
            detail = next(iter(detail.splitlines()), "git merge-base failed")
            violations.append(f"{role_name}: git merge-base failed: {detail}")
    return violations, skipped
