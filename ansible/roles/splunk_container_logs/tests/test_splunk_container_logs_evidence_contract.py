"""Role-local contracts for deployment evidence publication."""

import ast
from pathlib import Path
import unittest


ROLE = Path(__file__).resolve().parents[1]
INPUT_PLUGIN = ROLE / "action_plugins" / "splunk_container_logs_input_diagnostics.py"
HELM_PLUGIN = ROLE / "action_plugins" / "splunk_container_logs_helm_diagnostics.py"
TASK_SOURCES = (
    ROLE / "tasks" / "preflight.yml",
    ROLE / "tasks" / "kubernetes" / "input.yml",
    ROLE / "tasks" / "kubernetes" / "helm.yml",
)

CLASSIFICATION_KEYS = (
    "helm_command_error",
    "unsupported_parameter",
    "reset_values_rejected",
    "chart_schema_marker",
    "template_yaml_marker",
    "timeout_marker",
    "unknown",
)
PUBLICATION_TASKS = (
    "Publish the sanitized shared HEC input diagnostic report",
    "Publish the sanitized Kubernetes input diagnostic report",
    "Publish only the safe Helm failure report",
)
INPUT_CONDITION_NAMES = (
    "owner_id_type",
    "owner_id_nonempty",
    "owner_id_pattern",
    "hec_endpoint_type",
    "hec_endpoint_nonempty",
    "hec_endpoint_hostname",
    "hec_endpoint_path",
    "hec_endpoint_no_query",
    "hec_endpoint_no_fragment",
    "hec_endpoint_no_username",
    "hec_endpoint_no_password",
    "hec_endpoint_scheme",
    "hec_index_type",
    "hec_index_nonempty",
    "hec_token_type",
    "hec_token_or_secret",
    "tls_verify_boolean",
    "allow_insecure_http_boolean",
    "ca_file_type",
    "start_at_allowed",
    "queue_size_valid",
    "queue_disk_valid",
    "collector_url_for_docker",
)
KUBERNETES_CONDITION_NAMES = (
    "kubeconfig_string",
    "kubeconfig_nonempty",
    "kube_context_string",
    "kube_context_nonempty",
    "cluster_name_string",
    "cluster_name_nonempty",
    "namespace_dns_label",
    "release_dns_label",
    "existing_secret_string",
    "existing_secret_empty_or_name",
    "secret_excludes_token",
    "secret_excludes_ca_file",
    "node_selector_mapping",
    "node_selector_nonempty",
    "node_selector_os_linux",
    "node_selector_arch_amd64",
    "tolerations_sequence",
    "tolerations_not_string",
    "log_paths_sequence",
    "log_paths_not_string",
    "log_paths_nonempty",
    "log_paths_unique",
    "log_paths_include_pods",
    "log_paths_supported_roots",
    "persistent_paths_valid",
    "chart_url_string",
    "chart_url_https",
)
INPUT_TYPE_VARIABLES = (
    "splunk_container_logs_owner_id",
    "splunk_container_logs_hec_endpoint",
    "splunk_container_logs_hec_index",
    "splunk_container_logs_hec_token",
    "splunk_container_logs_mode",
    "splunk_container_logs_k8s_existing_secret",
    "splunk_container_logs_tls_verify",
    "splunk_container_logs_allow_insecure_http",
    "splunk_container_logs_ca_file",
    "splunk_container_logs_start_at",
    "splunk_container_logs_queue_size",
    "splunk_container_logs_queue_max_disk_mib",
    "splunk_container_logs_collector_url",
)
KUBERNETES_TYPE_VARIABLES = (
    "splunk_container_logs_kubeconfig",
    "splunk_container_logs_kube_context",
    "splunk_container_logs_k8s_cluster_name",
    "splunk_container_logs_k8s_namespace",
    "splunk_container_logs_k8s_release",
    "splunk_container_logs_k8s_existing_secret",
    "splunk_container_logs_hec_token",
    "splunk_container_logs_ca_file",
    "splunk_container_logs_k8s_node_selector",
    "splunk_container_logs_k8s_tolerations",
    "splunk_container_logs_k8s_log_paths",
    "splunk_container_logs_k8s_checkpoint_path",
    "splunk_container_logs_k8s_queue_path",
    "splunk_container_logs_chart_url",
)
TYPE_CODES = {
    "text",
    "unsafe_text",
    "unicode_text",
    "boolean",
    "integer",
    "float",
    "list",
    "mapping",
    "null",
    "tuple",
    "set",
    "sequence",
    "vault_text",
    "undefined",
    "other",
    "evaluation_error",
}


def input_plugin_assignments():
    tree = ast.parse(INPUT_PLUGIN.read_text(encoding="utf-8"))
    values = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if isinstance(target, ast.Name):
            values[target.id] = ast.literal_eval(node.value)
    return values


class SplunkContainerLogsEvidenceContract(unittest.TestCase):
    def test_input_diagnostics_catalogues_and_types_are_static(self):
        actual = input_plugin_assignments()
        self.assertEqual(
            tuple(name for name, _ in actual["CONDITION_CATALOGUE"]),
            INPUT_CONDITION_NAMES,
        )
        self.assertEqual(
            tuple(name for name, _ in actual["KUBERNETES_CONDITION_CATALOGUE"]),
            KUBERNETES_CONDITION_NAMES,
        )
        self.assertEqual(tuple(actual["TYPE_VARIABLES"]), INPUT_TYPE_VARIABLES)
        self.assertEqual(
            tuple(actual["KUBERNETES_TYPE_VARIABLES"]),
            KUBERNETES_TYPE_VARIABLES,
        )
        self.assertEqual(
            set(actual["TYPE_CODES"].values()) | {actual["EVALUATION_ERROR"], "other"},
            TYPE_CODES,
        )

    def test_helm_diagnostics_identity_and_classifications_are_static(self):
        source = HELM_PLUGIN.read_text(encoding="utf-8")
        tree = ast.parse(source)
        assignments = {
            target.id: ast.literal_eval(node.value)
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
            and target.id in {"CLASSIFICATION_KEYS", "FQCN", "PROVENANCE"}
        }

        self.assertEqual(tuple(assignments["CLASSIFICATION_KEYS"]), CLASSIFICATION_KEYS)
        self.assertEqual(assignments["FQCN"], "kubernetes.core.helm")
        self.assertEqual(assignments["PROVENANCE"], "post_failure_loader_snapshot")

    def test_role_tasks_publish_each_sanitized_diagnostic_report(self):
        source = "\n".join(path.read_text(encoding="utf-8") for path in TASK_SOURCES)
        for task_name in PUBLICATION_TASKS:
            with self.subTest(task_name=task_name):
                self.assertIn(task_name, source)


if __name__ == "__main__":
    unittest.main()
