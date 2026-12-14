# Ludus role standard

This standard applies to every role in the ludus-roles source. The 17 existing
roles were aligned with this standard in version 2.0.0.

## Naming

A new role name has the form `ludus_<name>`. It may end in `_windows` or
`_linux` only when the name is otherwise unclear about its platform or a
counterpart for the other platform exists. The repository name, the directory
under `ansible/roles/`, and `role_name` in `meta/main.yml` are the same string.

Every variable is prefixed with the full role name, including a platform suffix
when the name has one. The installed identity is `dotknewt.<role_name>`.

The repository URL is `https://github.com/dotknewt/<repository>`, without a
`.git` suffix.

## Versions and repositories

Each role is its own repository. Ansible Galaxy is the release channel; a
role not yet imported there installs from its repository or from this source.
The ludus-roles source also carries each role as a submodule pinned to one
commit. A pin must be on the role's pushed `main`, because Ludus cannot fetch
an unpushed commit; the general tests enforce this. A pin need not be the
newest commit.

Ludus 2.3.11 is the minimum supported Ludus version.

## Role metadata

Every role has `meta/main.yml` with exactly these top-level keys, in this
order:

```yaml
galaxy_info:
  role_name: <directory name>
  author: dotknewt
  description: <one plain sentence: what the role installs or configures>
  license: AGPL-3.0-or-later
  min_ansible_version: "2.16"
  platforms:
    - name: <Debian|Ubuntu|Windows>
      versions: ["<release>"]
  galaxy_tags:
    - <windows and/or linux>
    - <what is installed or configured; one or more>
    - <function; one or more from the fixed list>
    - ludus
    - lab
dependencies: []
collections: []
```

`galaxy_info` has exactly these keys, in the order shown:
`role_name`, `author`, `description`, `license`, `min_ansible_version`,
`platforms`, and `galaxy_tags`.

The description is one plain sentence ending in a period. It has no line break,
does not contain "ansible role", and says what the role installs or configures.
It has no filler such as "An Ansible Role that".

Platforms use only names and versions accepted by the ansible-lint metadata
schema. Versions are non-empty. Debian and Ubuntu must not use `all`.
Linux platform versions use release codenames, such as Debian bookworm or
Ubuntu jammy.

For Windows, list quoted server release strings. A server release stands for
its client generation: Windows Server 2016, 2019, and 2022 cover Windows 10,
and Windows Server 2025 covers Windows 11. Use `Windows: ["all"]` only when
client support is not covered by a server release list.

When a Linux release is unknown, declare Debian trixie and Ubuntu jammy only,
for the Linux families the role supports. Kali is covered by Debian and is not
listed in `meta/main.yml`.

Galaxy tags contain lowercase letters and digits only. Their order is one or
two operating-system tags from `windows` and `linux` (with `windows` before
`linux` when both are present), followed by one or more subject tags, followed
by one or more function tags, followed by `ludus` and `lab`. Subject tags are
not operating-system tags, function tags, `ludus`, or `lab`.

The fixed function tags are:

`logging`, `monitoring`, `testing`, `security`, `forensics`, `networking`,
`containers`, `cicd`, and `licensing`.

The `windows` tag is present if and only if a Windows platform is declared.
The `linux` tag is present if and only if a Debian or Ubuntu platform is
declared.

Both `dependencies` and `collections` are always present. `collections` lists
every collection used by the role's YAML except `ansible.builtin` and
`ansible.legacy`, sorted alphabetically. It is generated from the same scan
that feeds the README data.

The function tag list is extended by editing this standard and the
`FUNCTION_TAGS` constant in `tools/rolelib.py` together.

The metadata validates against the kept copy of the ansible-lint metadata
schema in `tests/fixtures/ansible-lint-meta.schema.json`. Its upstream commit
is recorded in the adjacent `.source` file.

## Dependencies

Every role another role needs is listed in the caller's
`meta/requirements.yml`. The entry is a mapping with `name` and `src`, and
optionally `version` (any git ref; omit it to follow the dependency's default
branch):

```yaml
- name: dotknewt.example_role
  src: https://github.com/dotknewt/example_role
```

Do not put role entries in `dependencies` in `meta/main.yml`. A dependency
mapping there passes unrecognised keys such as `src` and `version` to the
dependency role as role parameters. `meta/requirements.yml` is read only by
`ansible-galaxy` at install time: it fetches the listed roles but does not run
them.

Run a required role with `ansible.builtin.include_role` or
`ansible.builtin.import_role`. If it must run before the caller's own work,
make that role inclusion the caller's first task. A blueprint that installs a
role alone through its `requirements.yml` gets the roles listed in that file
fetched automatically.

The `dependencies` key in `meta/main.yml` is always present and always an empty
list:

```yaml
dependencies: []
```

The general checks require every included `dotknewt.*` role to be declared in
`meta/requirements.yml`, and every declared `dotknewt.*` requirement to be
included. Requirements use the repository URL.

## Input specifications

Every role has `meta/argument_specs.yml`. It is the source of truth for public
inputs. Each public variable is a top-level option with `type`, `required`,
and `description`, plus `default` when it has one. Variables in `vars/` and
internal variables prefixed with `_` are not listed.

Nested sub-options are written only when a nested value is required in a range
configuration or in `defaults/main.yml`.

Options that name a path on the managed host use `type: str`. Do not use
`type: path`, because Ansible expands `~` and environment variables during
validation on the controller before role tasks see the value.

`defaults/main.yml` and `meta/argument_specs.yml` contain the same option names
and default values. An always-required input has `required: true` and no
default. An input required only in some modes, on some platforms, or as one of
several alternatives remains optional, with its condition in the description
and its task assertion retained.

A default is computed when a string contains a `lookup`, `query`, or `q` call,
when any string nested at any depth in a list or dictionary value, including
nested keys, contains one, or when it references by whole-word name another
computed default; references are transitive. Keep the value in
`defaults/main.yml`, but omit `default`, set `required: false`, and describe
how it is computed in the argument spec. Ansible templates argument-spec
defaults during validation, including when the option is overridden; repeating
the lookup can therefore fail validation.
Every other default is repeated identically in the spec, including plain Jinja
references to other variables.

## README

Every role README has these sections, in this order:

1. Title and the one-sentence description from `meta/main.yml`.
2. **Platforms**: the metadata platforms plus Windows 10, Windows 11, and
   Kali where applicable.
3. **Install**: the role's `requirements.yml` entry with `name` and `src`, its
   declared role requirements, and its required collections.
4. **Range Config**: a `roles:` block and one `role_vars:` block listing every
   option with its default. Add `# required` after every required option. Do
   not use a `global_role_vars` block; shared Splunk inputs are under
   `role_vars`. An optional option without a spec default appears as a
   commented-out line so the role can compute its default.
5. **Variables**: a table of name, type, default, required status, and
   description.
6. **Additional information**: role-specific content that is neither stale nor
   duplicated above, such as examples, operating notes, verification notes, or
   a retained `global_role_vars` example.
7. **License and attribution**: include retained MIT notices.

Sections 1 through 5 are rendered from metadata and argument specifications and
checked by the general tests. Sections 6 and 7 are free text. When content is
removed from a README, other than content rendered in sections 1 through 5,
list it in the pull request description.

Roles listed in `GALAXY_ROLES` in `tools/role_readme.py` get a Galaxy example.
Their Install section includes inline-labeled Galaxy and Git examples. The
Galaxy example includes the `ansible-galaxy role install` command and omits
only the primary role's `src`; declared role dependencies retain their `src`
and optional `version`. The Git example retains the primary role's repository
URL as a fallback. Roles not in the publication set keep only the Git example.

## Licensing and ignored files

Each role repository has the AGPL `LICENSE` and this `.gitignore`:

```gitignore
# Files
.env
*.swp
*.swo
*~

# Agent files
settings.local.json
docs/superpowers/
.superpowers/
/.opencode/.council-review-tmp/

# OS generated files
.DS_Store

# Python files
.venv/
__pycache__/
.pytest_cache/
*.pyc

# Project scratch
.tmp/
.ansible/
```

## Tests

General checks live in `ludus-roles/tests/` and run over the checked-out role
repositories. They report a clear failure when role repositories are not
initialized.

Each role has at least `tests/syntax.yml`, a playbook that applies the role.
Additional tests are optional. Role-specific tests remain in the role
repository.

Static tests are named `tests/test_*static.py`, use `unittest`, and run from
the role root with no arguments. The ludus-roles source documents a second
command that runs every role's static tests across the checked-out roles.
Pytest and Ansible suites remain per role.

## Changing a role

1. Commit and push the change to the role's `main`.
2. Import the role into Galaxy as described in
   [galaxy-publishing.md](galaxy-publishing.md).

Moving the submodule pin in ludus-roles is not part of releasing a Galaxy
role; its pin may lag and can be moved at any time. The pin is required only
for a role that is not on Galaxy and is distributed through the ludus-roles
source. For such a role, replace step 2: in ludus-roles, check the role out
at the pushed commit, run `git add ansible/roles/<role>`, and commit.

When metadata or argument specs change, regenerate the README block with
`tools/role_readme.py --write <role directory>`.
