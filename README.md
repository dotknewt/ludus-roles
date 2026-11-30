# dotknewt ludus-roles

Ansible roles for Ludus ranges by dotknewt.

## Quick start

Add this source to Ludus and install all roles:

```text
ludus source add https://github.com/dotknewt/ludus-roles --all
```

Blueprints should refer to installed roles by their namespaced identity,
`dotknewt.<role_name>`. For example, use `dotknewt.linux_install_docker` and
`dotknewt.ludus_install_minikube`.

## Roles

| Installed name | Description | Version | Collections |
| --- | --- | --- | --- |
| `dotknewt.atomic_red_team` | Install Invoke-AtomicRedTeam and its atomics on Windows and Linux. | 1.0.0 | `ansible.windows` |
| `dotknewt.linux_gitlab_ce` | An Ansible Role that installs a Gitlab CE instance and optionnaly create groups and users. | 1.0.0 | `community.general` |
| `dotknewt.linux_gitlab_runner` | Install and configure a Docker-executor GitLab Runner | 1.0.0 | - |
| `dotknewt.linux_install_docker` | Install Docker on a Ludus Debian VM | 1.0.0 | - |
| `dotknewt.linux_k3s_bootstrap` | Install a pinned native single-node K3s prerequisite | 1.0.0 | - |
| `dotknewt.linux_logging` | Install auditd and Laurel with a separately managed Linux audit policy fragment | 1.0.0 | - |
| `dotknewt.linux_splunk_server` | Installs Splunk Enterprise on Linux for Ludus ranges | 1.0.0 | `community.general` |
| `dotknewt.ludus_bridge_promisq` | Configure a single-node Ludus range bridge on its Proxmox host | 1.0.0 | - |
| `dotknewt.ludus_install_malcolm` | Install and configure Malcolm on a Ludus Debian VM | 1.0.0 | `ansible.posix`, `community.crypto` |
| `dotknewt.ludus_install_minikube` | Install Minikube tooling on a Ludus Debian VM | 1.0.0 | - |
| `dotknewt.ludus_install_remnux` | An Ansible Role that installs REMnux on Ubuntu 24.04 systems | 1.0.0 | - |
| `dotknewt.ludus_install_sysmon` | Install and configure Sysmon on supported Windows hosts. | 1.0.0 | `ansible.windows`, `community.windows` |
| `dotknewt.ludus_rearm_windows` | Rearm Windows hosts | 1.0.0 | `ansible.windows` |
| `dotknewt.splunk_container_logs` | Collect existing container logs for Splunk Platform HEC | 1.0.0 | `kubernetes.core` |
| `dotknewt.splunk_forwarder` | Install and configure Splunk Universal Forwarder on Linux and Windows. | 1.0.0 | `ansible.windows` |
| `dotknewt.windows_logging_policy` | Native readable Windows domain logging policy state and preflight helpers | 1.0.0 | `ansible.windows` |
| `dotknewt.windows_sysinternals` | Install the Sysinternals suite to a tools directory on Windows hosts. | 1.0.0 | `ansible.windows`, `community.windows` |

Collections are listed when a role's YAML uses a collection other than
ansible.builtin and ansible.legacy. The table was derived
by scanning role YAML module keys.

## Tests

Install PyYAML, then run the metadata and source checks from the repository root:

```text
python3 -m unittest discover -s tests
```

The test suite requires PyYAML.

## Versioning

Each role has `meta/version.yml` containing a semantic version in
`MAJOR.MINOR.PATCH` form. Any commit that changes a role's files must bump that
role's version. A major bump is a breaking variable or behavior change, a minor
bump adds a feature, and a patch bump fixes a defect.

Blueprints in other sources can reference these roles without listing them in
their `requirements.yml`. Ludus may report `UndeclaredDependency` warnings for
those references; the warning does not change the installed role identity.

## License

This source is licensed under AGPL-3.0-or-later. Per-role attribution sections
are retained in the role READMEs, including retained upstream notices for
third-party or derived content.
