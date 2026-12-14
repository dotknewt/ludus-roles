#!/usr/bin/env python3
"""Run the offline checks required before manually publishing a role."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Callable

import yaml

from role_readme import (
    render_block,
    replace_block,
)
from rolelib import (
    ROOT,
    declared_role_requirements,
    included_role_names,
    repository_url,
    role_meta,
)


def _failure(step: str, message: str) -> str:
    return f"{step}: {' '.join(message.split())}"


def _role_path(role_name: str) -> tuple[Path | None, list[str]]:
    if (
        not role_name
        or Path(role_name).is_absolute()
        or Path(role_name).name != role_name
        or role_name in {".", ".."}
    ):
        return None, [
            _failure("traversal", f"role is not a directory name: {role_name!r}")
        ]
    roles = ROOT / "ansible" / "roles"
    role = roles / role_name
    try:
        resolved = role.resolve()
        if resolved.parent != roles.resolve():
            return None, [_failure("traversal", f"role escapes {roles}")]
    except RuntimeError:
        return None, [_failure("traversal", f"role symlink loop: {role}")]
    except OSError as error:
        return None, [_failure("traversal", str(error))]
    if not role.is_dir():
        return None, [_failure("role", f"role directory does not exist: {role}")]
    return role, []


def _check_metadata(role: Path, role_name: str) -> tuple[str | None, str | None]:
    try:
        metadata = role_meta(role)
        info = metadata.get("galaxy_info")
        if not isinstance(info, dict) or info.get("role_name") != role_name:
            return None, _failure(
                "metadata", "galaxy_info.role_name does not match the directory"
            )
        block = render_block(role)
    except (
        AttributeError,
        KeyError,
        OSError,
        TypeError,
        ValueError,
        yaml.YAMLError,
    ) as error:
        return None, _failure("metadata", str(error))
    return block, None


def _check_readme(role: Path, expected: str) -> str | None:
    readme = role / "README.md"
    try:
        current = readme.read_text()
        replaced = replace_block(current, expected)
    except (OSError, UnicodeError, ValueError) as error:
        return _failure("README", str(error))
    if replaced != current:
        return _failure("README", "generated block is stale")
    return None


def _check_dependencies(role: Path) -> str | None:
    try:
        declared = declared_role_requirements(role)
        included = included_role_names(role)
    except (OSError, TypeError, ValueError, yaml.YAMLError) as error:
        return _failure("dependencies", str(error))

    problems = []
    for name in sorted(included):
        if name.startswith("dotknewt.") and name not in declared:
            problems.append(f"{name} is included but not declared")
    for name, requirement in sorted(declared.items()):
        if requirement.get("kind") == "dependency":
            problems.append(f"{name} is declared in meta/main.yml")
        if not name.startswith("dotknewt."):
            problems.append(f"{name} is not a supported local role")
            continue
        dependency_name = name.split(".", 1)[1]
        if requirement.get("src") != repository_url(dependency_name):
            problems.append(f"{name} does not use its repository URL")
        dependency_path = ROOT / "ansible" / "roles" / dependency_name
        roles_root = (ROOT / "ansible" / "roles").resolve()
        if dependency_path.is_symlink():
            try:
                dependency_path.resolve()
            except RuntimeError:
                problems.append(f"{name} is a symlink loop")
            else:
                problems.append(f"{name} is a symlinked local role")
            continue
        try:
            dependency_path.resolve().relative_to(roles_root)
        except (OSError, RuntimeError, ValueError):
            problems.append(f"{name} resolves outside the local roles directory")
        if not dependency_path.is_dir():
            problems.append(f"{name} is not available locally")
        elif not any(dependency_path.iterdir()):
            problems.append(f"{name} is empty")
    if problems:
        return _failure("dependencies", "; ".join(problems))
    return None


def _syntax_uses_role(playbook: Path, role_name: str) -> bool:
    document = yaml.safe_load(playbook.read_text())
    if not isinstance(document, list):
        return False
    accepted = {f"dotknewt.{role_name}", "{{ playbook_dir | dirname }}"}
    for play in document:
        if not isinstance(play, dict) or not isinstance(play.get("roles"), list):
            continue
        for entry in play["roles"]:
            if isinstance(entry, str) and entry in accepted:
                return True
            if isinstance(entry, dict):
                selected = entry.get("role", entry.get("name"))
                if selected in accepted:
                    return True
    return False


def _check_syntax(role: Path, role_name: str) -> str | None:
    playbook = role / "tests" / "syntax.yml"
    if not playbook.is_file():
        return _failure("syntax", "tests/syntax.yml is absent")
    try:
        if not _syntax_uses_role(playbook, role_name):
            return _failure(
                "syntax", "tests/syntax.yml does not apply the selected role"
            )
    except (OSError, TypeError, ValueError, yaml.YAMLError) as error:
        return _failure("syntax", str(error))
    return None


def _reject_external_symlinks(source: Path) -> str | None:
    for path in source.rglob("*"):
        if not path.is_symlink():
            continue
        return _failure(
            "layout",
            f"symlinks are not supported in staged roles: {path}",
        )
    return None


def _copy_role(source: Path, destination: Path) -> None:
    problem = _reject_external_symlinks(source)
    if problem:
        raise ValueError(problem)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source,
        destination,
        symlinks=True,
        ignore=shutil.ignore_patterns(".git"),
    )


def _isolated_environment(run_root: Path, installed_roles: Path) -> dict[str, str]:
    home = run_root / "home"
    cache = run_root / "cache"
    ansible_home = run_root / "ansible"
    for path in (home, cache, ansible_home, installed_roles):
        path.mkdir(parents=True, exist_ok=True)
    config = run_root / "ansible.cfg"
    config.write_text("[defaults]\n")
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("ANSIBLE_")
    }
    environment.update(
        {
            "HOME": str(home),
            "XDG_CACHE_HOME": str(cache),
            "ANSIBLE_HOME": str(ansible_home),
            "ANSIBLE_CONFIG": str(config),
            "ANSIBLE_ROLES_PATH": str(installed_roles),
            "ANSIBLE_COLLECTIONS_PATH": str(run_root / "collections"),
            "ANSIBLE_LOCAL_TEMP": str(run_root / "local"),
            "ANSIBLE_REMOTE_TEMP": str(run_root / "remote"),
            "ANSIBLE_NOCOLOR": "1",
            "ANSIBLE_FORCE_COLOR": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(run_root / "tmp"),
        }
    )
    for path in (
        run_root / "collections",
        run_root / "local",
        run_root / "remote",
        run_root / "tmp",
    ):
        path.mkdir(parents=True, exist_ok=True)
    return environment


def _lint_layout(
    name: str,
    layout: Path,
    role_path: Path,
    executable: str,
    environment: dict[str, str],
    runner: Callable[..., subprocess.CompletedProcess] | None = None,
) -> str | None:
    if runner is None:
        runner = subprocess.run
    playbook = layout / "roles" / role_path / "tests" / "syntax.yml"
    result = runner(
        [executable, "--offline", str(playbook)],
        cwd=layout,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        details = (result.stdout + result.stderr).strip() or "ansible-lint failed"
        role_root = layout / "roles" / role_path
        if str(role_root) not in details:
            details = f"no staged role diagnostic for {role_root}; {details}"
        return _failure("lint", f"{layout.name}: {details}")
    return None


def _list_tasks(
    layout: Path,
    role_path: Path,
    executable: str,
    environment: dict[str, str],
) -> str | None:
    playbook = layout / "roles" / role_path / "tests" / "syntax.yml"
    result = subprocess.run(
        [executable, "--list-tasks", str(playbook)],
        cwd=layout,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        details = (result.stdout + result.stderr).strip() or "task listing failed"
        return _failure("tasks", f"{layout.name}: {details}")
    role_root = layout / "roles" / role_path
    task_marker = f"{role_root} :"
    if not any(
        line.lstrip().startswith(task_marker)
        and line.lstrip()[len(task_marker) :].strip()
        for line in result.stdout.splitlines()
    ):
        return _failure(
            "tasks", f"{layout.name}: no staged role tasks listed for {role_root}"
        )
    return None


def _stage_dependencies(role: Path, installed: Path) -> None:
    for dependency_name in declared_role_requirements(role):
        if not dependency_name.startswith("dotknewt."):
            continue
        dependency = ROOT / "ansible" / "roles" / dependency_name.split(".", 1)[1]
        _copy_role(dependency, installed / dependency_name)


def _run_lints(
    role: Path,
    role_name: str,
    executable: str,
    tasks_executable: str,
) -> list[str]:
    scratch = ROOT / ".tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    failures = []
    with tempfile.TemporaryDirectory(
        prefix="galaxy-preflight-", dir=scratch
    ) as temporary:
        run_root = Path(temporary)
        for layout_name, role_path in (
            ("standalone", Path(role_name)),
            ("namespaced", Path(f"dotknewt.{role_name}")),
        ):
            layout = run_root / layout_name
            _copy_role(role, layout / "roles" / role_path)
            installed = layout / "installed"
            _stage_dependencies(role, installed)
            environment = _isolated_environment(layout, installed)
            problem = _lint_layout(
                role_name, layout, role_path, executable, environment
            )
            if problem:
                failures.append(problem)
                continue
            problem = _list_tasks(layout, role_path, tasks_executable, environment)
            if problem:
                failures.append(problem)
    return failures


def _find_ansible_tools() -> tuple[str | None, str | None]:
    lint = shutil.which("ansible-lint")
    playbook = shutil.which("ansible-playbook")
    if lint and playbook and Path(lint).parent == Path(playbook).parent:
        return lint, playbook

    local_bin = ROOT / ".venv" / "bin"
    local_lint = local_bin / "ansible-lint"
    local_playbook = local_bin / "ansible-playbook"
    if local_lint.is_file() and local_playbook.is_file():
        return str(local_lint), str(local_playbook)
    return None, None


def _find_ansible_lint() -> str | None:
    return _find_ansible_tools()[0]


def _find_ansible_playbook() -> str | None:
    return _find_ansible_tools()[1]


def preflight(
    role: Path,
    role_name: str,
    executable: str | None = None,
    tasks_executable: str | None = None,
) -> list[str]:
    failures = []
    source_problem = _reject_external_symlinks(role)
    if source_problem:
        return [source_problem]
    expected, problem = _check_metadata(role, role_name)
    if problem:
        failures.append(problem)
        return failures
    readme_problem = _check_readme(role, expected)
    if readme_problem:
        failures.append(readme_problem)
    dependency_problem = _check_dependencies(role)
    if dependency_problem:
        failures.append(dependency_problem)
    syntax_problem = _check_syntax(role, role_name)
    if syntax_problem:
        failures.append(syntax_problem)
    if executable is None:
        executable = _find_ansible_lint()
    if tasks_executable is None:
        tasks_executable = _find_ansible_playbook()
    if not executable or not tasks_executable:
        missing = []
        if not executable:
            missing.append("ansible-lint")
        if not tasks_executable:
            missing.append("ansible-playbook")
        failures.append(_failure("tools", ", ".join(missing) + " is not available"))
        return failures
    if failures:
        return failures
    try:
        failures.extend(_run_lints(role, role_name, executable, tasks_executable))
    except (OSError, ValueError, yaml.YAMLError) as error:
        failures.append(_failure("layout", str(error)))
    return failures


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print("arguments: provide exactly one role directory name", file=sys.stderr)
        return 2
    role_name = arguments[0]
    role, failures = _role_path(role_name)
    if role is not None:
        failures.extend(preflight(role, role_name))
    for failure in failures:
        print(f"FAIL {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
