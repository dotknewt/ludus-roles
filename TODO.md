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

## GAL-001: Automate standalone Galaxy imports

Status: done (2026-12-14, `5e7aef4`). `tools/galaxy_release.py` has a
read-only `plan` and an `import` that submits the named roles; releasing is
push, then import, as [docs/galaxy-publishing.md](docs/galaxy-publishing.md)
describes. Verified by 31 simulated-response tests and a live `plan`; no live
import was run. Two small robustness notes are parked in the
[result](../../wiki/Machine/Outputs/ludus-roles/2026-12-14-ansible-galaxy/phase-1/result.md).

## GAL-002: Publish eligible standalone roles

Status: proposed. Import the 15 unpublished roles with
`tools/galaxy_release.py import` and bring `ludus_docker` and `ludus_sysmon`
up to pushed `main`. The phase 2 handoff predates the plain release process;
its verification steps are optional. [Phase 2 handoff](../../wiki/Machine/Outputs/ludus-roles/2026-12-14-ansible-galaxy/phase-2/handoff.md)

## GAL-003: Build the Splunk collection pilot

Status: proposed. Use GAL-002's reviewed sources to package the server,
forwarder and container logs. [Phase 3 handoff](../../wiki/Machine/Outputs/ludus-roles/2026-12-14-ansible-galaxy/phase-3/handoff.md)

## GAL-004: Verify the Splunk collection in Ludus

Status: proposed. Test GAL-003 against existing blueprints and verify
rollback to standalone roles. [Phase 4 handoff](../../wiki/Machine/Outputs/ludus-roles/2026-12-14-ansible-galaxy/phase-4/handoff.md)
