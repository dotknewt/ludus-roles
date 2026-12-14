# Developing ludus-roles

This repository is the shared development checkout for the roles: it mounts
each role as a git submodule under `ansible/roles/` and holds the tests and
tools shared by all roles. A role's own code and README live in that role's
repository. Ansible Galaxy is the release channel; a submodule pin does not
have to follow each change of a role that is on Galaxy.

## Working copy

Clone with `git clone --recurse-submodules`, or run
`git submodule update --init --recursive` afterwards. Set up the environment per
[instructions/dev-tools.instructions.md](instructions/dev-tools.instructions.md).

## Checks

```text
.venv/bin/python -m unittest discover -s tests
.venv/bin/python tools/role_readme.py --check
.venv/bin/python tools/run_role_static_tests.py
```

Releasing a role is two steps, push and import; see
[docs/galaxy-publishing.md](docs/galaxy-publishing.md). The checks above are
for work on this repository and do not gate a release.

Role-specific test suites live in each role's `tests/` directory.

## Role standard

[docs/role-standard.md](docs/role-standard.md) defines the role layout, the
README sections and how to change a role.

## Documentation

Each role's README is linked from the role table in the root
[README](README.md); update the table when a role is added, renamed or
removed. Its Collections column is derived by scanning role YAML module keys. Put everything a user must know to use a role correctly in that
role's README, even when another repository owns the detail; state the
required steps there and link to the owner for reference material. Notes for
people changing a role go in a `DEVELOPER.md` in the role's repository.
