"""Exercise the real Bash gate with an isolated, read-only fake Salesforce CLI."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "scripts" / "sf-deploy-gate"


class DeployGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = self.root / "calls.jsonl"
        fake = self.root / "sf"
        fake.write_text(
            """#!/usr/bin/env python3
import json, os, sys
with open(os.environ['SF_TEST_CALLS'], 'a', encoding='utf-8') as stream:
    stream.write(json.dumps(sys.argv[1:]) + '\\n')
if sys.argv[1:] != ['org', 'list', '--skip-connection-status', '--json']:
    raise SystemExit(99)
print(json.dumps({'result': {'nonScratchOrgs': [{
    'alias': 'My Org', 'username': 'test@example.invalid',
    'instanceUrl': 'https://example.my.salesforce.com',
    'isSandbox': os.environ['SF_TEST_BUCKET'] == 'sandbox'
}]}}))
""",
            encoding="utf-8",
        )
        fake.chmod(0o755)

    def run_gate(self, command, mode="prod-check", bucket="sandbox", options=()):
        env = {
            "PATH": str(self.root) + os.pathsep + os.defpath,
            "HOME": str(self.root),
            "LANG": "C.UTF-8",
            "SF_TEST_CALLS": str(self.log),
            "SF_TEST_BUCKET": bucket,
        }
        result = subprocess.run(
            ["bash", str(GATE), mode, *options],
            check=False,
            input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_alias_is_classified_and_production_confirmation_is_preserved(self):
        sandbox = self.run_gate('sf project deploy start -o "My Org"')
        self.assertTrue(sandbox["continue"])
        self.assertIn("classified as sandbox", sandbox["systemMessage"])
        production = self.run_gate(
            'sf project deploy start -o "My Org"', bucket="production"
        )
        self.assertEqual(production["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(
            "explicitly confirmed",
            production["hookSpecificOutput"]["permissionDecisionReason"],
        )
        confirmed = self.run_gate(
            'CONFIRM_PROD=1 sf project deploy quick -o "My Org"', bucket="production"
        )
        self.assertTrue(confirmed["continue"])
        deleted = self.run_gate(
            'sf project delete source -o "My Org"',
            mode="destructive",
            bucket="production",
        )
        self.assertEqual(deleted["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(
            "never allowed", deleted["hookSpecificOutput"]["permissionDecisionReason"]
        )
        for line in self.log.read_text(encoding="utf-8").splitlines():
            self.assertEqual(
                json.loads(line), ["org", "list", "--skip-connection-status", "--json"]
            )

    def test_dynamic_and_multiple_targets_never_reach_org_classification(self):
        for flag in (
            '-o "$ORG"',
            '-o "`get_org`"',
            '-o ""',
            "-o",
            '-o "My Org" -o another',
        ):
            with self.subTest(flag=flag):
                decision = self.run_gate(f"sf project deploy start {flag}")
                self.assertEqual(
                    decision["hookSpecificOutput"]["permissionDecision"], "deny"
                )
        self.assertFalse(self.log.exists())

    def test_codex_ignores_inline_marker_and_requires_its_own_confirmation(self):
        command = 'CONFIRM_PROD=1 sf project deploy quick -o "My Org"'
        denied = self.run_gate(
            command, bucket="production", options=("--client", "codex")
        )
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(
            "confirm production deploy to My Org",
            denied["hookSpecificOutput"]["permissionDecisionReason"],
        )
        allowed = self.run_gate(
            command, bucket="production", options=("--client", "codex", "--confirmed")
        )
        self.assertTrue(allowed["continue"])
        self.assertTrue(allowed["prodConfirmationUsed"])


if __name__ == "__main__":
    unittest.main()
