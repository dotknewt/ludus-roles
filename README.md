# dotknewt ludus-roles

Ansible roles for Ludus ranges by dotknewt.

## Quick start

Add this source to Ludus and install all roles:

```text
ludus source add https://github.com/dotknewt/ludus-roles --all
```

Ludus 2.3.11 or newer is required because the roles are git submodules; older
versions were not checked.

Blueprints should refer to installed roles by their namespaced identity,
`dotknewt.<role_name>`. For example, use `dotknewt.linux_install_docker` and
`dotknewt.ludus_install_minikube`.

## Roles

| Installed name | Description | Repository | Collections |
| --- | --- | --- | --- |
| `dotknewt.atomic_red_team` | Install Invoke-AtomicRedTeam and its atomics on Windows and Linux. | [ludus_atomic_red_team](https://github.com/dotknewt/ludus_atomic_red_team) | `ansible.windows` |
| `dotknewt.linux_gitlab_ce` | Install GitLab CE and optionally create groups and users. | [ludus_gitlab_ce](https://github.com/dotknewt/ludus_gitlab_ce) | `community.general` |
| `dotknewt.linux_gitlab_runner` | Install and configure a Docker-executor GitLab Runner. | [ludus_gitlab_runner](https://github.com/dotknewt/ludus_gitlab_runner) | - |
| `dotknewt.linux_install_docker` | Install Docker on a Ludus Debian VM. | [ludus_docker](https://github.com/dotknewt/ludus_docker) | - |
| `dotknewt.linux_k3s_bootstrap` | Install a pinned native single-node K3s prerequisite. | [ludus_k3s_bootstrap](https://github.com/dotknewt/ludus_k3s_bootstrap) | - |
| `dotknewt.linux_logging` | Install auditd and Laurel with a separately managed Linux audit policy fragment. | [ludus_logging_linux](https://github.com/dotknewt/ludus_logging_linux) | - |
| `dotknewt.linux_splunk_server` | Installs Splunk Enterprise on Linux for Ludus ranges. | [ludus_splunk_server](https://github.com/dotknewt/ludus_splunk_server) | `community.general` |
| `dotknewt.ludus_bridge_promisq` | Configure a single-node Ludus range bridge on its Proxmox host. | [ludus_bridge_promisq](https://github.com/dotknewt/ludus_bridge_promisq) | - |
| `dotknewt.ludus_install_malcolm` | Install and configure Malcolm on a Ludus Debian VM. | [ludus_malcolm](https://github.com/dotknewt/ludus_malcolm) | `ansible.posix`, `community.crypto` |
| `dotknewt.ludus_install_minikube` | Install Minikube tooling on a Ludus Debian VM. | [ludus_minikube](https://github.com/dotknewt/ludus_minikube) | - |
| `dotknewt.ludus_install_remnux` | Install REMnux on Ubuntu 24.04. | [ludus_remnux](https://github.com/dotknewt/ludus_remnux) | - |
| `dotknewt.ludus_install_sysmon` | Install and configure Sysmon on supported Windows hosts. | [ludus_sysmon](https://github.com/dotknewt/ludus_sysmon) | `ansible.windows`, `community.windows` |
| `dotknewt.ludus_rearm_windows` | Rearm the Windows evaluation license. | [ludus_rearm_windows](https://github.com/dotknewt/ludus_rearm_windows) | `ansible.windows` |
| `dotknewt.splunk_container_logs` | Collect existing container logs for Splunk Platform HEC. | [ludus_splunk_container_logs](https://github.com/dotknewt/ludus_splunk_container_logs) | `kubernetes.core` |
| `dotknewt.splunk_forwarder` | Install and configure Splunk Universal Forwarder on Linux and Windows. | [ludus_splunk_forwarder](https://github.com/dotknewt/ludus_splunk_forwarder) | `ansible.windows` |
| `dotknewt.windows_logging_policy` | Configure Windows domain logging policy and check its preconditions. | [ludus_logging_gpo](https://github.com/dotknewt/ludus_logging_gpo) | `ansible.windows` |
| `dotknewt.windows_sysinternals` | Install the Sysinternals suite to a tools directory on Windows hosts. | [ludus_sysinternals](https://github.com/dotknewt/ludus_sysinternals) | `ansible.windows`, `community.windows` |

Collections are listed when a role's YAML uses a collection other than
ansible.builtin and ansible.legacy. The table was derived by scanning role YAML
module keys.

## Install a single role

```yaml
roles:
  - name: dotknewt.splunk_forwarder
    src: https://github.com/dotknewt/ludus_splunk_forwarder
    version: 1.1.0
```

Roles that a role requires are fetched automatically from its
`meta/requirements.yml`. Each role's README lists the collections it needs.

## Versions

Each role's version is the git tag in its own repository. This source pins every
role to a tagged commit. See [docs/role-standard.md](docs/role-standard.md) for
the version rules and release procedure.

## Development

Clone with `git clone --recurse-submodules`, or run
`git submodule update --init --recursive` afterwards. Set up the environment per
[instructions/dev-tools.instructions.md](instructions/dev-tools.instructions.md).

```text
.venv/bin/python -m unittest discover -s tests
.venv/bin/python tools/role_readme.py --check
.venv/bin/python tools/run_role_static_tests.py
```

Role-specific test suites live in each role's `tests/` directory.

## License

This source is licensed under AGPL-3.0-or-later. Per-role attribution sections
are retained in the role READMEs, including retained upstream notices for
third-party or derived content.
