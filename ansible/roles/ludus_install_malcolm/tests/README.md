# Local Validation

The behavioral suite runs production task includes against pytest temporary
directories. It does not install packages, modify sysctls, control systemd, or
use the host Docker daemon. Service tests provide PATH-scoped fake executables.
The guest VM must already be powered on and reachable before the role runs; VM
lifecycle management belongs to Ludus, not this guest-level role.

## Prerequisites

- Python capable of creating a venv (validated with Python 3.14.7)
- Git
- A real `cisagov/Malcolm` checkout whose `HEAD` is the pinned
  `07bbccdfe2732fb5c5147070cdfca2857b85bacc` commit (`v26.08.0`)
- Network access while creating the tools environment and while the source
  installation test builds its scratch Malcolm venv

The upstream checkout is a test fixture and provenance source, not a deployment
source. Tests reject a checkout at another commit. Paths are caller-selected;
the suite contains no fixed scratch-tool or upstream-source location.

## Setup

Run from the repository root. Set `MALCOLM_UPSTREAM_SOURCE` to the real pinned
checkout before invoking pytest.

```bash
export MALCOLM_TEST_ROOT="${MALCOLM_TEST_ROOT:-$(mktemp -d)}"
python3 -m venv "$MALCOLM_TEST_ROOT/venv"
"$MALCOLM_TEST_ROOT/venv/bin/pip" install --requirement ansible/roles/ludus_install_malcolm/tests/requirements.txt
"$MALCOLM_TEST_ROOT/venv/bin/ansible-galaxy" collection install --requirements-file ansible/roles/ludus_install_malcolm/tests/requirements.yml --collections-path "$MALCOLM_TEST_ROOT/collections"
export MALCOLM_TEST_VENV="$MALCOLM_TEST_ROOT/venv"
export ANSIBLE_PLAYBOOK="$MALCOLM_TEST_VENV/bin/ansible-playbook"
export ANSIBLE_COLLECTIONS_PATH="$MALCOLM_TEST_ROOT/collections"
export ANSIBLE_ROLES_PATH="$PWD/ansible/roles"
export MALCOLM_UPSTREAM_SOURCE="/path/to/pinned/Malcolm"
git -C "$MALCOLM_UPSTREAM_SOURCE" rev-parse HEAD
git -C "$MALCOLM_UPSTREAM_SOURCE" describe --tags --exact-match HEAD
```

The two Git commands must print the approved commit and `v26.08.0`.

## Commands

Run the full behavioral suite once on the integrated state:

```bash
PYTHONDONTWRITEBYTECODE=1 "$MALCOLM_TEST_VENV/bin/pytest" -q ansible/roles/ludus_install_malcolm/tests
```

Syntax-check the complete role, including its Docker dependency:

```bash
"$ANSIBLE_PLAYBOOK" --syntax-check --inventory localhost, ansible/roles/ludus_install_malcolm/tests/syntax.yml
```

Lint the complete production role and changed Docker dependency interface:

```bash
"$MALCOLM_TEST_VENV/bin/ansible-lint" -x 'var-naming,yaml[line-length]' ansible/roles/ludus_install_malcolm ansible/roles/linux_install_docker/defaults/main.yml ansible/roles/linux_install_docker/tasks/main.yml
```

`var-naming` is excluded because `ludus_install_docker_user` in the dependency defaults lacks the `linux_install_docker_` role prefix.
`yaml[line-length]` is excluded only in ansible-lint because exact commits,
schemas, argv, and validation expressions are clearer intact. Standalone
yamllint applies the repository's explicit policy, which disables only line
length:

```bash
"$MALCOLM_TEST_VENV/bin/yamllint" -d '{extends: default, rules: {line-length: disable}}' ansible/roles/ludus_install_malcolm
```

`test_documentation.py` validates the role's exact public variable coverage,
local recovery guarantees, and VM acceptance checklist. Range configuration and official schema validation belong to the integrating
repository rather than this role-local suite.
