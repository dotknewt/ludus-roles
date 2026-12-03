# TODO

## CI-001: Basic CI in each role repository

Status: proposed

Outcome: a failing check in one role blocks only that role's pull requests,
never ludus-roles.

Scope:

- All 17 role repositories under `dotknewt`.
- Run the role's own `tests/` on pull requests to the role's `main`.
- Spend CI time only on changes to role code: Ansible-loaded paths
  (`tasks/`, `handlers/`, `defaults/`, `vars/`, `meta/`, `templates/`,
  `files/`, `library/`, `module_utils/`, `*_plugins/`). Docs, root files and
  `tests/`-only changes do not start a run.

Acceptance criteria:

- A pull request changing loaded content in a role runs that role's tests
  and reports a status check.
- A docs-only pull request in a role starts no job.
- Role CI definitions are maintained in one place, not copied 17 times by
  hand.

Open questions:

- Reusable workflow (for example in ludus-roles or a dedicated repository)
  called from each role, or a synced copy?
- What runs the role tests outside ludus-roles, given they run today through
  `tools/run_role_static_tests.py` in a ludus-roles checkout?
- Should a tests-only change in a role run its tests?

Known first failures: `ludus_splunk_server` HEC contract checks (see that
role's `TODO.md`).

Depends on: pin-automation plan (loaded-path rule in `tools/rolelib.py`).
