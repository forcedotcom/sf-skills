"""Z01: every over-length description is found, and only `config.description` may be cut.

Runs scripts/check-descriptions.py on a fictional `.agent` fixture. The decision
depends on where a description lives, never on its wording, so constraints
phrased without "never" or "only" still go to a rewrite.

Run from the skill folder: python3 -m unittest discover tests -v
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "check-descriptions.py"

_spec = importlib.util.spec_from_file_location("check_descriptions", SCRIPT)
checker = importlib.util.module_from_spec(_spec)
sys.modules["check_descriptions"] = checker
_spec.loader.exec_module(checker)

PAD = " Context for the caller." * 12  # pushes any sentence past 255 chars
CONSTRAINTS = [
    "Always confirm the appointment date before booking.",
    "Cannot be used for refunds.",
    "Should run after the caller is verified.",
    "Not for prescription questions.",
    "Prohibited for callers under 16.",
    "Requires a verified caller.",
]


def fixture() -> str:
    actions = "\n".join(
        f'        lookup_{i}:\n            description: "{c}{PAD}"\n            target: "flow://Lookup_{i}"'
        for i, c in enumerate(CONSTRAINTS)
    )
    return f'''config:
    developer_name: "Fictional_Clinic_Voice"
    description: "This assistant helps callers of Fictional Clinic.{PAD}"

variables:
    caller_verified: mutable boolean = False
        description: "Set once the caller is verified.{PAD}"

start_agent agent_router:
    description: "Routes callers to the right subagent."
    reasoning:
        instructions: ->
            | Route the caller.
        actions:
            go_to_booking: @utils.transition to @subagent.booking
                description: "Use when the caller wants to book.{PAD}"

subagent booking:
    description: "Books appointments at Fictional Clinic."
    actions:
{actions}
        save_choice:
            description: 'It''s the caller''s choice.{PAD}'
            inputs:
                choice: string
                    description: >
                        The clinic the caller picked.{PAD}
            outputs:
                saved: boolean
                    description: Saved flag.{PAD}
'''


class CheckDescriptionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.findings = {(f.kind, f.name): f for f in checker.check(fixture())}

    def test_every_over_length_description_is_found(self):
        self.assertEqual(len(self.findings), 6 + 6, sorted(self.findings))

    def test_only_config_is_cut_ok(self):
        cut = [key for key, f in self.findings.items() if f.fix == "cut-ok"]
        self.assertEqual(cut, [("config", "config")])

    def test_constraints_without_keywords_go_to_rewrite(self):
        for i, sentence in enumerate(CONSTRAINTS):
            with self.subTest(sentence):
                self.assertEqual(self.findings[("action", f"lookup_{i}")].fix, "rewrite")

    def test_locations_are_named(self):
        for key in [("variable", "caller_verified"), ("transition", "go_to_booking"),
                    ("action", "save_choice"), ("action input", "choice"), ("action output", "saved")]:
            with self.subTest(key):
                self.assertIn(key, self.findings)
                self.assertEqual(self.findings[key].fix, "rewrite")

    def test_short_descriptions_pass(self):
        self.assertEqual(checker.check('config:\n    description: "Short."\n'), [])

    def test_cli_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.agent"
            bad.write_text(fixture(), encoding="utf-8")
            good = Path(tmp) / "good.agent"
            good.write_text('config:\n    description: "Short."\n', encoding="utf-8")
            run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], capture_output=True, text=True)
            self.assertEqual(run(str(good)).returncode, 0)
            result = run(str(bad), "--json")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(len(json.loads(result.stdout)), 12)
            usage = run()
            self.assertEqual(usage.returncode, 2)
            self.assertTrue(usage.stderr.startswith("Usage:"), usage.stderr)
            missing = run(str(Path(tmp) / "missing.agent"))
            self.assertEqual(missing.returncode, 2)
            self.assertIn("no such file", missing.stderr)
            self.assertNotIn("Traceback", missing.stderr)


if __name__ == "__main__":
    unittest.main()
