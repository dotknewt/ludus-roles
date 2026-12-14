"""Show and update the Ansible Galaxy state of the repository's roles."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
OWNER = "dotknewt"
GALAXY_URL = (
    "https://galaxy.ansible.com/api/v1/roles/?owner__username={owner}&name={role}"
)
_SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True)
class RemoteRefs:
    main: str | None
    tag: str | None
    tag_commit: str | None


@dataclass(frozen=True)
class GalaxyRole:
    commit: str
    versions: tuple[str, ...]


class LookupFailed(Exception):
    """A remote Git or Galaxy lookup could not be completed."""


def _version_key(version):
    match = _SEMVER.match(version)
    if match is None:
        return (-1, -1, -1, version)
    return (*map(int, match.groups()), "")


def parse_ls_remote(output: str) -> RemoteRefs:
    main = None
    tags = {}
    peeled = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 2:
            continue
        commit, ref = fields[0], fields[1]
        if ref == "refs/heads/main":
            main = commit
        elif ref.startswith("refs/tags/") and ref.endswith("^{}"):
            tag_ref = ref[: -len("^{}")]
            tag_name = tag_ref.removeprefix("refs/tags/")
            if _SEMVER.match(tag_name):
                peeled[tag_name] = commit
        elif ref.startswith("refs/tags/"):
            tag_name = ref.removeprefix("refs/tags/")
            if _SEMVER.match(tag_name):
                tags[tag_name] = commit

    if not tags:
        return RemoteRefs(main, None, None)
    tag = max(tags, key=_version_key)
    return RemoteRefs(main, tag, peeled.get(tag, tags[tag]))


def remote_refs(role_dir: Path) -> RemoteRefs:
    try:
        checkout = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=role_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LookupFailed(f"git checkout lookup failed: {exc}") from exc
    if checkout.returncode != 0:
        detail = (checkout.stderr or "").strip()
        raise LookupFailed(f"git checkout lookup failed: {detail}")
    checkout_root = (checkout.stdout or "").strip()
    if not checkout_root or Path(checkout_root).resolve() != role_dir.resolve():
        raise LookupFailed(f"{role_dir} is not a role checkout")

    command = [
        "git",
        "ls-remote",
        "origin",
        "refs/heads/main",
        "refs/tags/*",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=role_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LookupFailed(f"git lookup failed: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        raise LookupFailed(f"git lookup failed: {detail}")
    return parse_ls_remote(result.stdout or "")


def parse_galaxy(payload: dict) -> GalaxyRole | None:
    count = payload.get("count")
    if count == 0:
        return None
    if count != 1:
        raise LookupFailed("Galaxy response has unexpected result count")
    result = payload["results"][0]
    commit = result.get("commit")
    if not isinstance(commit, str) or not commit:
        raise ValueError("Galaxy response has no commit")
    versions = tuple(
        sorted(
            (
                version["name"]
                for version in result.get("summary_fields", {}).get("versions", [])
            ),
            key=_version_key,
            reverse=True,
        )
    )
    return GalaxyRole(commit, versions)


def galaxy_lookup(role: str) -> GalaxyRole | None:
    url = GALAXY_URL.format(owner=OWNER, role=role)
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            payload = json.loads(response.read())
        return parse_galaxy(payload)
    except Exception as exc:
        raise LookupFailed(f"Galaxy lookup failed: {exc}") from exc


def status(
    refs: RemoteRefs | None,
    galaxy: GalaxyRole | None,
    galaxy_known: bool,
) -> str:
    if not galaxy_known:
        return "unknown"
    if galaxy is None:
        return "unpublished"
    if refs is None or refs.main is None:
        return "unknown"
    if galaxy.commit == refs.main:
        if refs.tag is None or refs.tag in galaxy.versions:
            return "current"
        return "behind"
    return "behind"


def run_import(role: str) -> tuple[int, str]:
    interpreter_galaxy = Path(sys.executable).with_name("ansible-galaxy")
    executable = (
        str(interpreter_galaxy) if interpreter_galaxy.exists() else "ansible-galaxy"
    )
    command = [executable, "role", "import", OWNER, role]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
        )
    except FileNotFoundError:
        return 127, "ansible-galaxy not found"
    except subprocess.TimeoutExpired:
        return (
            124,
            "ansible-galaxy timed out after 600s; "
            "the import may still complete on Galaxy",
        )
    except OSError as exc:
        return 1, f"ansible-galaxy failed: {exc}"
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def _role_state(role, root, refs_function, lookup_function):
    role_dir = root / "ansible" / "roles" / role
    try:
        refs = refs_function(role_dir)
    except LookupFailed:
        refs = None
    try:
        galaxy = lookup_function(role)
        galaxy_known = True
    except LookupFailed:
        galaxy = None
        galaxy_known = False
    return refs, galaxy, galaxy_known


def _short(value, unknown=False):
    if value is None:
        return "?" if unknown else "-"
    return value[:7]


def _ascii(value):
    return str(value).encode("ascii", "backslashreplace").decode("ascii")


def _plan_line(role, refs, galaxy, galaxy_known):
    state = status(refs, galaxy, galaxy_known)
    refs_unknown = refs is None
    galaxy_unknown = not galaxy_known
    notes = []
    if (
        refs is not None
        and refs.main is not None
        and refs.tag_commit is not None
        and refs.main != refs.tag_commit
    ):
        notes.append(f"main differs from {refs.tag}")
    if (
        refs is not None
        and refs.tag is not None
        and galaxy is not None
        and refs.tag not in galaxy.versions
    ):
        notes.append(f"tag {refs.tag} not on Galaxy")
    tag = "?" if refs_unknown else refs.tag if refs.tag is not None else "-"
    main = _short(refs.main if refs is not None else None, refs_unknown)
    commit = _short(
        galaxy.commit if galaxy is not None else None,
        galaxy_unknown,
    )
    version = (
        galaxy.versions[0]
        if galaxy is not None and galaxy.versions
        else "?"
        if galaxy_unknown
        else "-"
    )
    return _ascii(
        f"{role}: {state} main={main} tag={tag} galaxy={commit} "
        f"version={version}{' ' if notes else ''}{' '.join(notes)}"
    )


def _print_import_output(out, role, returncode, output):
    if returncode:
        print(_ascii(f"{role}: FAILED"), file=out)
        if output:
            print(
                _ascii(output),
                end="" if output.endswith("\n") else "\n",
                file=out,
            )


def main(
    argv=None,
    *,
    root=ROOT,
    refs=remote_refs,
    lookup=galaxy_lookup,
    importer=run_import,
    out=sys.stdout,
) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    plan_parser = commands.add_parser("plan")
    plan_parser.add_argument("roles", nargs="*")
    import_parser = commands.add_parser("import")
    import_parser.add_argument("roles", nargs="+")
    arguments = parser.parse_args(argv)

    role_root = root / "ansible" / "roles"
    try:
        available = {path.name for path in role_root.iterdir() if path.is_dir()}
    except OSError:
        print(_ascii(f"roles directory unavailable: {role_root}"), file=sys.stderr)
        return 2
    selected = arguments.roles or sorted(available)
    for role in selected:
        if role not in available:
            print(_ascii(f"unknown role: {role}"), file=sys.stderr)
            return 2

    if arguments.command == "plan":
        for role in selected:
            state = _role_state(role, root, refs, lookup)
            print(_plan_line(role, *state), file=out)
        return 0

    failed = False
    for role in selected:
        role_refs, role_galaxy, galaxy_known = _role_state(role, root, refs, lookup)
        if status(role_refs, role_galaxy, galaxy_known) == "current":
            print(
                _ascii(f"{role}: skipped, Galaxy already has {role_galaxy.commit[:7]}"),
                file=out,
            )
            continue
        returncode, output = importer(role)
        if returncode:
            failed = True
            _print_import_output(out, role, returncode, output)
            continue
        try:
            imported = lookup(role)
        except LookupFailed:
            print(_ascii(f"{role}: submitted; Galaxy state unknown"), file=out)
            continue
        if role_refs is None or role_refs.main is None:
            print(_ascii(f"{role}: submitted; Galaxy state unknown"), file=out)
        elif imported is None or imported.commit != role_refs.main:
            galaxy_commit = (
                imported.commit[:7] if imported is not None else "no such role"
            )
            print(
                _ascii(
                    f"{role}: FAILED: Galaxy has {galaxy_commit}, "
                    f"main is {role_refs.main[:7]}"
                ),
                file=out,
            )
            if output:
                print(
                    _ascii(output),
                    end="" if output.endswith("\n") else "\n",
                    file=out,
                )
            failed = True
        else:
            versions = ", ".join(imported.versions)
            print(
                _ascii(f"{role}: imported {imported.commit[:7]} versions {versions}"),
                file=out,
            )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
