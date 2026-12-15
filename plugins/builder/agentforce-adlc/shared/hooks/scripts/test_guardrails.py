"""Regression tests for guardrails.py command classification."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().with_name("guardrails.py")


class GuardrailsHookTests(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.TemporaryDirectory()
        Path(self.project.name, "sfdx-project.json").write_text("{}")

    def tearDown(self):
        self.project.cleanup()

    def run_hook(self, command: str) -> subprocess.CompletedProcess:
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=payload,
            capture_output=True,
            text=True,
            cwd=self.project.name,
        )

    def decision(self, command: str) -> str | None:
        result = self.run_hook(command)
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return None
        return json.loads(result.stdout)["hookSpecificOutput"].get("permissionDecision")


class ChainedCommandTests(GuardrailsHookTests):
    def test_bare_sf_agent_publish_is_denied(self):
        self.assertEqual(
            self.decision("sf agent publish authoring-bundle --api-name X"), "deny"
        )

    def test_echo_then_sf_agent_publish_is_denied(self):
        self.assertEqual(
            self.decision("echo publishing; sf agent publish authoring-bundle --api-name X"),
            "deny",
        )

    def test_echo_and_sf_apex_with_delete_is_denied(self):
        self.assertEqual(
            self.decision('echo "cleanup:" && sf apex run -o dev <<< "DELETE FROM Account"'),
            "deny",
        )

    def test_echo_then_deploy_and_force_push_is_denied(self):
        self.assertEqual(
            self.decision(
                "echo ok; sf project deploy start --source-dir force-app "
                "&& git push --force origin main"
            ),
            "deny",
        )


class OutputOnlyCommandTests(GuardrailsHookTests):
    def test_plain_echo_stays_output_only(self):
        result = self.run_hook("echo hello")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_plain_printf_stays_output_only(self):
        result = self.run_hook("printf 'hello'")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
