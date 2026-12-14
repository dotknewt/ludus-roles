# ludus-roles

Ludus Ansible roles. Each role is its own repository, pinned here as a git
submodule under `ansible/roles/`. Paths below are relative to this
repository's root.

- Before changing a role, read `DEVELOPER.md`: working copy, checks, role
  standard, and documentation rules.
- Before preparing, publishing, updating, verifying, or rolling back an
  Ansible Galaxy release, read [the publishing runbook](docs/galaxy-publishing.md).
  Also read it before changing the Galaxy preflight, the published role
  list, or generated installation instructions.
- Set up tools per `instructions/dev-tools.instructions.md`.
- Run the checks listed in `DEVELOPER.md`; the shared suite is
  `.venv/bin/python -m unittest discover -s tests`.
- When the operator reports a deploy failure with host output, record that
  output as the expected state before changing the role, and show the
  changed condition evaluated against it. Report the fix as unverified on a
  live range until a deploy is run.
