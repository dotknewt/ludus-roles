# Manual Galaxy publication

This repository keeps Galaxy publication manual. The README generator's
publication set is deliberately small, but the offline preflight accepts any
checked-out role candidate. A tag in the role repository is not a publication.

## Offline preflight

Run this from the parent `ludus-roles` checkout:

```console
PATH="$PWD/.tmp/galaxy-tools/bin:$PATH" \
  .venv/bin/python tools/galaxy_preflight.py ludus_docker
```

Set up the separate release-check environment first as described in
[the project-local tool instructions](../instructions/dev-tools.instructions.md).
Keep its bin directory first in `PATH` so `ansible-lint` and
`ansible-playbook` are discovered as a matching pair. The preflight fails when
either tool is unavailable instead of combining tools from different
environments.

The command is read-only with respect to the role source. It checks metadata,
the generated README block, declared local dependencies, and
`tests/syntax.yml`. It then runs `ansible-lint --offline` against that
playbook in both standalone and namespaced temporary layouts. The layouts use
isolated home, cache, Ansible roles, collection and temporary paths. The
temporary data is under ignored `.tmp/` storage and is removed after the run.
The syntax playbook is linted only; it must never be executed as a deployment
playbook.

After Galaxy verification, the generated pilot README must show both forms,
with no primary role version pin:

```console
ansible-galaxy role install dotknewt.ludus_docker
```

```yaml
roles:
  - name: dotknewt.ludus_docker
```

```yaml
roles:
  - name: dotknewt.ludus_docker
    src: https://github.com/dotknewt/ludus_docker
```

Keep the hand-written sections after the generated block unchanged. Check the
rendered output with:

```console
.venv/bin/python tools/role_readme.py --check
```

`GALAXY_ROLES` in `tools/role_readme.py` is the generator's publication set.
It controls whether a README gets Galaxy and Git examples; it is not proof
that a role has been imported. For an authorized generator change, regenerate
the selected role explicitly and then check it:

```console
.venv/bin/python tools/role_readme.py --write ansible/roles/ludus_docker
.venv/bin/python tools/role_readme.py --check ansible/roles/ludus_docker
```

## First import

For the first publication, keep the generated README Git-only. Do not add the
Galaxy install example yet. Do not import until the tested role repository
commit is pushed and the following checks are clean:

```console
.venv/bin/python -m unittest discover -s tests
.venv/bin/python tools/role_readme.py --check
.venv/bin/python tools/run_role_static_tests.py
PATH="$PWD/.tmp/galaxy-tools/bin:$PATH" \
  .venv/bin/python tools/galaxy_preflight.py ludus_docker
```

Record the role commit, environment, lint version and check results. In the
individual role repository, create the first semantic version tag only when
requesting the first import. Once any version exists, every import that
delivers a changed commit requires a new, higher tag. Re-importing the same
commit and lint-only verification do not require a higher tag. Never move a tag
after publication. Configure any Galaxy token privately; do not put it in this
repository, examples or logs.

Request the import manually and review the imported commit, metadata, warnings
and server-side lint result:

```console
ansible-galaxy role import dotknewt ludus_docker
ansible-galaxy role import dotknewt ludus_docker --status
```

The import result, not the existence of a tag, is the evidence that the role
is published. If the imported commit or lint result is wrong, stop and keep
consumers on the Git source. After the first import succeeds, install by name
in a clean environment and verify that it contains the reviewed commit before
regenerating the README. Regenerate and publish the README commit separately
from the role import.

## Clean verification and one blueprint

Use a new clean environment outside the development checkout for each
installation check. Verify the installed files and role identity:

```console
ansible-galaxy role install dotknewt.ludus_docker
ansible-galaxy role install 'dotknewt.ludus_docker,<IMPORTED_VERSION>'
```

An install by name selects the highest version imported into Galaxy. Use the
exact version command only when `<IMPORTED_VERSION>` was actually imported.
Inspect the installed source, metadata and version, and confirm the name-only
installation came from Galaxy and matches the reviewed commit before changing
the pilot blueprint.

Change one pilot blueprint only after the clean installation succeeds. Keep
the role reference in `range-config.yml` unchanged:

```yaml
roles:
  - dotknewt.ludus_docker
```

Replace only the dependency entry in a saved `requirements.yml`:

```yaml
roles:
  - name: dotknewt.ludus_docker
```

Install dependencies, verify the intended Galaxy copy, and manually deploy the
pilot range twice. Review the second run for unexpected changes. Publication
does not authorize an automatic import, push or deployment.

## Updates and rollback

For an update, make and review the role change, run the full checks again, and
record the new commit before requesting another manual import. If a version
already exists, create a new higher tag for the changed release; this is not
needed to re-import the same commit or for lint-only verification. Repeat clean
installation by name and exact version, verify that both installed sources
match the reviewed commit, then retest one pilot blueprint.
Update the published list only after the import, clean install and Ludus
verification all succeed. Keep the Git fallback in the generated README and
consumer documentation.

The role repository commit and push are separate from the parent checkout pin.
Push and verify the role repository first, then update the parent submodule pin
only after the role commit has passed the local checks. Galaxy's unversioned
import follows the role repository's imported `main` content; an exact version
install follows the separately imported tag. Record both commits when they
differ and do not treat a tag as evidence that `main` contains it.

Before switching the pilot to Galaxy, record the full Git SHA of the last
known-good role commit. If the pilot fails, restore the Git entry below.
This example selects the Docker syntax fix at `6bf1135`. Replace the SHA
with your recorded commit if it differs. Do not rely on a moving branch.

```yaml
roles:
  - name: dotknewt.ludus_docker
    src: https://github.com/dotknewt/ludus_docker
    version: "6bf11354dd08110863967654403941530773e4d6"
```

Reinstall in a clean role location so an existing Galaxy copy cannot mask
the rollback. Compare the installed files with the recorded commit before
retrying. Do not move a published tag,
silently change other roles, or advertise a version whose imported commit has
not been reviewed.
