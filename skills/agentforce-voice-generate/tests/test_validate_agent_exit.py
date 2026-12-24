"""Exit codes of scripts/validate-agent.mjs, against a stub compiler.

The stub stands in for a local salesforce/agentscript build: it exports
compileSource() and returns a canned V2 voice config, so these tests need
Node but no real compiler build.

Run from the skill folder: python3 -m unittest discover tests -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "validate-agent.mjs"
NODE = shutil.which("node")

STUB = """export function compileSource(source) {
  return { diagnostics: %s, output: { agent_version: { modality_parameters: %s } } };
}
"""
ERROR = {"severity": 1, "message": "No start_agent block found",
         "range": {"start": {"line": 0, "character": 0}}}


def voice(persona_id: str) -> dict:
    return {"voice": {"voice2_config": {"outbound": {"voice_id": persona_id}}}}


@unittest.skipUnless(NODE, "node not installed")
class ValidateAgentExitTest(unittest.TestCase):
    def run_validator(self, modality: dict, *flags: str,
                      diagnostics: list | None = None) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "packages" / "agentforce" / "dist"
            dist.mkdir(parents=True)
            (dist / "index.js").write_text(STUB % (json.dumps(diagnostics or []), json.dumps(modality)), encoding="utf-8")
            agent = Path(tmp) / "fictional.agent"
            agent.write_text('config:\n    agent_name: "Fictional"\n', encoding="utf-8")
            env = dict(os.environ, AGENTSCRIPT_HOME=tmp)
            return subprocess.run([NODE, str(SCRIPT), *flags, str(agent)],
                                  capture_output=True, text=True, env=env)

    def test_placeholder_persona_id_is_a_blocking_exit(self):
        result = self.run_validator(voice("<catalog hash for this voice>"), "--dump-voice")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("PUBLISH BLOCKER (outbound)", result.stdout)
        self.assertIn("1 publish blocker(s)", result.stdout)
        self.assertIn("Don't invent an ID", result.stdout)
        self.assertIn("The file compiles", result.stdout)

    def test_blocker_with_errors_does_not_claim_a_clean_compile(self):
        result = self.run_validator(voice("<catalog hash>"), "--dump-voice", diagnostics=[ERROR])
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("1 error(s)", result.stdout)
        self.assertIn("Fix the errors above first", result.stdout)
        self.assertNotIn("The file compiles", result.stdout)

    def test_placeholder_in_a_language_entry_also_blocks(self):
        modality = voice("a1b2c3d4e5f6")
        modality["voice"]["voice2_config"]["languages"] = [
            {"language_code": "fr_FR", "outbound": {"voice_id": "<catalog hash>"}}]
        result = self.run_validator(modality, "--dump-voice")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("PUBLISH BLOCKER (languages.fr_FR)", result.stdout)

    def test_catalog_persona_id_passes(self):
        result = self.run_validator(voice("a1b2c3d4e5f6"), "--dump-voice")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("PUBLISH BLOCKER", result.stdout)

    def test_elevenlabs_looking_id_is_a_check_not_a_blocker(self):
        result = self.run_validator(voice("vX7kQm2LpRa9TnBcYdEf"), "--dump-voice")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("CHECK (outbound)", result.stdout)

    def test_without_dump_voice_only_errors_count(self):
        result = self.run_validator(voice("<catalog hash for this voice>"))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("PUBLISH BLOCKER", result.stdout)

    def test_no_output_line_starts_with_fail(self):
        # The eval aggregator counts any stdout line starting with "FAIL:" as
        # a hard fail, and a failing first pass is expected while drafting.
        result = self.run_validator(voice("<catalog hash>"), "--dump-voice")
        self.assertFalse([l for l in result.stdout.splitlines() if l.startswith("FAIL:")])


if __name__ == "__main__":
    unittest.main()
