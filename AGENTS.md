# ludus-roles

Ludus Ansible roles. Each role is its own repository, released through
Ansible Galaxy and mounted here as a git submodule under `ansible/roles/`.
Paths below are relative to this repository's root.

- Releasing a role change is: push the role's `main`, then run
  `tools/galaxy_release.py import <role>`. Do not add checks, tags, records
  or a submodule pin update as required steps. Move a pin only for a role
  that is not on Galaxy, or when the operator asks.
- `tools/galaxy_release.py plan` is read-only. Run `import` only when the
  operator names the roles to import.

- Before changing a role, read `DEVELOPER.md`: working copy, checks, role
  standard, and documentation rules.
- Before importing a role into Ansible Galaxy or changing
  `tools/galaxy_release.py`, the Galaxy preflight, or generated installation
  instructions, read [docs/galaxy-publishing.md](docs/galaxy-publishing.md).
- Set up tools per `instructions/dev-tools.instructions.md`.
- Run the checks listed in `DEVELOPER.md`; the shared suite is
  `.venv/bin/python -m unittest discover -s tests`.
- When the operator reports a deploy failure with host output, record that
  output as the expected state before changing the role, and show the
  changed condition evaluated against it. Report the fix as unverified on a
  live range until a deploy is run.
