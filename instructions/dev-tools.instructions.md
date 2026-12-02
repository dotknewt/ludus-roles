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
