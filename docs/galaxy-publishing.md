# Publishing roles to Ansible Galaxy

Ansible Galaxy is the distribution channel for dotknewt Ludus roles. Each
role is imported from its own GitHub repository under the name
`dotknewt.<role_name>`. Commands below run from the `ludus-roles` checkout.

## Release a change

1. Push the change to the role's `main`.
2. Tell Galaxy:

   ```console
   .venv/bin/python tools/galaxy_release.py import ludus_docker
   ```

That is the whole process. The first import of a role and every later update
use the same command, and several roles can be named at once.

Galaxy adds one rule of its own. It turns each semantic-version tag
(`MAJOR.MINOR.PATCH`) into an installable version, and an install by name
selects the highest one. For a role that already has version tags, users
receive a change only after you push a higher tag on the new commit. Push
the tag before running the import. The tool does not create or require tags.

## See where every role stands

```console
.venv/bin/python tools/galaxy_release.py plan
```

`plan` changes nothing. For each role it prints the pushed `main`, the
newest version tag, the commit and newest version Galaxy has, and a status:

| Status | Meaning |
| --- | --- |
| `current` | Galaxy has the commit on pushed `main`. |
| `behind` | Galaxy imported a different commit than pushed `main`, or lacks the newest pushed tag. |
| `unpublished` | Galaxy has no such role. |
| `unknown` | The role's pushed state or Galaxy's answer could not be read, for example when offline or when the role submodule is not checked out. |

Two notes can follow a line. `main differs from <tag>` means pushed `main`
is not the commit of the newest tag, so an install by name does not yet
deliver it. `tag <tag> not on Galaxy` means the tag was pushed after the last
import. Name roles after `plan` to limit the report.

## What `import` does

For each named role, `import` runs `ansible-galaxy role import dotknewt
<role>`, waits for Galaxy, and prints the commit and versions Galaxy then
reports. A role whose status is `current` is skipped, so running the command
again after a failure only does what is left. One role failing does not stop
the others; the exit status is 1 when any role failed.

A role counts as failed when `ansible-galaxy` reports an error or when Galaxy
still shows a different commit afterwards. `submitted; Galaxy state unknown`
means the import was sent but the result could not be read back; run `plan`
to check.

The import uses your existing `ansible-galaxy` token, by default
`~/.ansible/galaxy_token`. Get one from <https://galaxy.ansible.com/ui/token>.
Without a token, Galaxy's own error is printed for that role. Keep the token
out of this repository.

## Optional

- `tools/galaxy_preflight.py <role>` lints a role offline the way Galaxy's
  importer does. Run it when you want to see lint findings before an import.
  Nothing requires it. Its tool environment is described in
  [the project-local tool instructions](../instructions/dev-tools.instructions.md).
- `GALAXY_ROLES` in `tools/role_readme.py` selects which role READMEs show a
  Galaxy install example. It is a README setting, not a release step.

## Install from Git instead

Any role can still be installed straight from its repository, at a branch,
tag or commit. Use this to hold a role back or to test an unreleased commit:

```yaml
roles:
  - name: dotknewt.ludus_docker
    src: https://github.com/dotknewt/ludus_docker
    version: "6bf11354dd08110863967654403941530773e4d6"
```

## The ludus-roles source

This repository is also a Ludus source that serves each role at its pinned
submodule commit. Moving a pin is needed only for a role that is not on
Galaxy and is distributed through `ludus source add`. See
[Changing a role](role-standard.md#changing-a-role).
