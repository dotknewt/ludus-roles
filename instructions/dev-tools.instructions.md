# Project-local development tools

Create the project-local Python environment with:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
```

Verify the Ansible and Python dependencies with:

```bash
.venv/bin/ansible-galaxy --version
.venv/bin/python -c "import yaml, jsonschema, jinja2"
```

## Galaxy release checks

The shared development pins intentionally stay unchanged. The offline Galaxy
preflight uses a separate ignored environment because the locally verified
release-check pair is `ansible-lint` 26.11.1 with `ansible-core` 2.21.7 on
Python 3.12.

Create the separate environment and install the pinned release-check tools:

```bash
uv venv --python 3.12 .tmp/galaxy-tools
uv pip install --python .tmp/galaxy-tools/bin/python \
  ansible-lint==26.11.1 ansible-core==2.21.7
```

Verify both executables from that same environment:

```bash
PATH="$PWD/.tmp/galaxy-tools/bin:$PATH" ansible-lint --version
PATH="$PWD/.tmp/galaxy-tools/bin:$PATH" ansible-playbook --version
```

Keep the release-check bin directory first in `PATH` while invoking the
repository's `.venv/bin/python`:

```bash
PATH="$PWD/.tmp/galaxy-tools/bin:$PATH" \
  .venv/bin/python tools/galaxy_preflight.py ludus_docker
```

If the separate environment is unavailable, the preflight uses
`.venv/bin/ansible-lint` and `.venv/bin/ansible-playbook` only when both
executables exist there. It never combines executables from different
environments; missing tools are a preflight failure.
