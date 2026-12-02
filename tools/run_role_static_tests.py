#!/usr/bin/env python3
"""Run every checked-out role's unittest-based static tests."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest

from rolelib import galaxy_info, role_dirs


TEST_PATTERN = "test_*static.py"
TAIL_LINES = 20


def has_static_tests(role: Path) -> bool:
    return any(path.is_file() for path in (role / "tests").glob(TEST_PATTERN))


def run_role(role: Path) -> tuple[str, str, str]:
    """Run static tests for one role and return its label, status, and output."""
    metadata_path = role / "meta" / "main.yml"
    try:
        role_name = galaxy_info(role)["role_name"]
        if not isinstance(role_name, str) or not role_name:
            raise ValueError("galaxy_info.role_name is missing")
    except Exception as error:
        return role.name, "FAIL", f"{metadata_path}: {error}"

    if not has_static_tests(role):
        return role_name, "NONE", ""

    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-p",
            TEST_PATTERN,
        ],
        cwd=role,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    output = result.stdout + result.stderr
    status = "PASS" if result.returncode == 0 else "FAIL"
    return role_name, status, output


def _output_tail(output: str) -> str:
    lines = output.rstrip().splitlines()
    if not lines:
        return "(no unittest output)"
    return "\n".join(lines[-TAIL_LINES:])


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    try:
        roles = [Path(argument) for argument in arguments] if arguments else role_dirs()
    except unittest.SkipTest as error:
        print(error, file=sys.stderr)
        return 2
    results = [run_role(role) for role in roles]

    for role_name, status, _output in results:
        print(f"{status} {role_name}")

    for role_name, status, output in results:
        if status == "FAIL":
            print(f"--- {role_name} ---")
            print(_output_tail(output))

    return 1 if any(status == "FAIL" for _role_name, status, _output in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
