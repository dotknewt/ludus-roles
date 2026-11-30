"""Role-local contracts for deployment evidence publication."""

import ast
from pathlib import Path
import unittest


ROLE = Path(__file__).resolve().parents[1]
HELM_PLUGIN = ROLE / "action_plugins" / "splunk_container_logs_helm_diagnostics.py"
TASK_SOURCES = (
    ROLE / "tasks" / "preflight.yml",
    ROLE / "tasks" / "kubernetes" / "input.yml",
    ROLE / "tasks" / "kubernetes" / "helm.yml",
)
PUBLICATION_TASKS = (
    "Publish the sanitized shared HEC input diagnostic report",
    "Publish the sanitized Kubernetes input diagnostic report",
    "Publish only the safe Helm failure report",
)


class SplunkContainerLogsEvidenceContract(unittest.TestCase):
    def test_helm_diagnostics_identity_is_static(self):
        source = HELM_PLUGIN.read_text(encoding="utf-8")
        tree = ast.parse(source)
        assignments = {
            target.id: ast.literal_eval(node.value)
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
            and target.id in {"FQCN", "PROVENANCE"}
        }

        self.assertEqual(assignments["FQCN"], "kubernetes.core.helm")
        self.assertEqual(assignments["PROVENANCE"], "post_failure_loader_snapshot")

    def test_role_tasks_publish_each_sanitized_diagnostic_report(self):
        source = "\n".join(
            path.read_text(encoding="utf-8") for path in TASK_SOURCES
        )
        for task_name in PUBLICATION_TASKS:
            with self.subTest(task_name=task_name):
                self.assertIn(task_name, source)


if __name__ == "__main__":
    unittest.main()
