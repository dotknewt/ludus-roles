# dotknewt ludus-roles

Ansible roles for Ludus ranges by dotknewt.

## Quick start

To use these roles independently of a blueprint, add this source to Ludus and
install all roles:

```text
ludus source add https://github.com/dotknewt/ludus-roles --all
```

Ludus 2.3.11 or newer is required because the roles are git submodules; older
versions were not checked.

When you add an [awesome-ludus](https://github.com/dotknewt/awesome-ludus)
blueprint, Ludus installs its declared role dependencies automatically. You do
not need to add this source separately for that workflow.

Blueprints should refer to installed roles by their namespaced identity,
`dotknewt.<role_name>`. For example, use `dotknewt.ludus_docker` and
`dotknewt.ludus_minikube`.

## Roles

Each role is its own repository, and its README is the guide for that role:
variables, a range config example, and anything it needs from outside this
source. Read it before using the role.

| Installed name | Description | Guide | Collections |
| --- | --- | --- | --- |
| `dotknewt.ludus_atomic_red_team` | Install Invoke-AtomicRedTeam and its atomics on Windows and Linux. | [README](https://github.com/dotknewt/ludus_atomic_red_team#readme) | `ansible.windows` |
| `dotknewt.ludus_gitlab_ce` | Install GitLab CE and optionally create groups and users. | [README](https://github.com/dotknewt/ludus_gitlab_ce#readme) | `community.general` |
| `dotknewt.ludus_gitlab_runner` | Install and configure a Docker-executor GitLab Runner. | [README](https://github.com/dotknewt/ludus_gitlab_runner#readme) | - |
| `dotknewt.ludus_docker` | Install Docker on a Ludus Debian VM. | [README](https://github.com/dotknewt/ludus_docker#readme) | - |
| `dotknewt.ludus_k3s_bootstrap` | Install a pinned native single-node K3s prerequisite. | [README](https://github.com/dotknewt/ludus_k3s_bootstrap#readme) | - |
| `dotknewt.ludus_logging_linux` | Install auditd and Laurel with a separately managed Linux audit policy fragment. | [README](https://github.com/dotknewt/ludus_logging_linux#readme) | - |
| `dotknewt.ludus_splunk_server` | Installs Splunk Enterprise on Linux for Ludus ranges. | [README](https://github.com/dotknewt/ludus_splunk_server#readme) | `community.general` |
| `dotknewt.ludus_bridge_promisq` | Configure a single-node Ludus range bridge on its Proxmox host. | [README](https://github.com/dotknewt/ludus_bridge_promisq#readme) | - |
| `dotknewt.ludus_malcolm` | Install and configure Malcolm on a Ludus Debian VM. | [README](https://github.com/dotknewt/ludus_malcolm#readme) | `ansible.posix`, `community.crypto` |
| `dotknewt.ludus_minikube` | Install Minikube tooling on a Ludus Debian VM. | [README](https://github.com/dotknewt/ludus_minikube#readme) | - |
| `dotknewt.ludus_remnux` | Install REMnux on Ubuntu 24.04. | [README](https://github.com/dotknewt/ludus_remnux#readme) | - |
| `dotknewt.ludus_sysmon` | Install and configure Sysmon on supported Windows hosts. | [README](https://github.com/dotknewt/ludus_sysmon#readme) | `ansible.windows`, `community.windows` |
| `dotknewt.ludus_rearm_windows` | Rearm the Windows evaluation license. | [README](https://github.com/dotknewt/ludus_rearm_windows#readme) | `ansible.windows` |
| `dotknewt.ludus_splunk_container_logs` | Collect existing container logs for Splunk Platform HEC. | [README](https://github.com/dotknewt/ludus_splunk_container_logs#readme) | `kubernetes.core` |
| `dotknewt.ludus_splunk_forwarder` | Install and configure Splunk Universal Forwarder on Linux and Windows. | [README](https://github.com/dotknewt/ludus_splunk_forwarder#readme) | `ansible.windows` |
| `dotknewt.ludus_logging_gpo` | Configure Windows domain logging policy and check its preconditions. | [README](https://github.com/dotknewt/ludus_logging_gpo#readme) | `ansible.windows` |
| `dotknewt.ludus_sysinternals` | Install the Sysinternals suite to a tools directory on Windows hosts. | [README](https://github.com/dotknewt/ludus_sysinternals#readme) | `ansible.windows`, `community.windows` |

Collections are listed when a role's YAML uses a collection other than
ansible.builtin and ansible.legacy. The table was derived by scanning role YAML
module keys.

## Install a single role

```yaml
roles:
  - name: dotknewt.ludus_splunk_forwarder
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

See [DEVELOPER.md](DEVELOPER.md) to work on this repository.

## License

This source is licensed under AGPL-3.0-or-later. Per-role attribution sections
are retained in the role READMEs, including retained upstream notices for
third-party or derived content.
