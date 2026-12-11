"""Behavior proofs for the agentforce-generate resolver in references/dependencies.md.

The resolver block is extracted from the doc and run as-is under bash, with a
throwaway HOME, working directory and SKILL_DIR, so the doc and the behavior
can't drift apart.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SKILL_TEXT = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
DEPENDENCIES_TEXT = (SKILL_ROOT / "references" / "dependencies.md").read_text(
    encoding="utf-8"
)

SIBLING = "$SKILL_DIR/../agentforce-generate/SKILL.md"
PROJECT_AGENTS = "$PWD/.agents/skills/agentforce-generate/SKILL.md"
HOME_AGENTS = "$HOME/.agents/skills/agentforce-generate/SKILL.md"
PROJECT_CLAUDE = "$PWD/.claude/skills/agentforce-generate/SKILL.md"
HOME_CLAUDE = "$HOME/.claude/skills/agentforce-generate/SKILL.md"
PRECEDENCE = (SIBLING, PROJECT_AGENTS, HOME_AGENTS, PROJECT_CLAUDE, HOME_CLAUDE)


def _resolver_from(text: str) -> str:
    match = re.search(
        r"```bash\n(# agentforce-generate-resolver\n.*?)\n```",
        text,
        re.DOTALL,
    )
    if not match:
        raise AssertionError("No agentforce-generate resolver block found")
    return match.group(1)


class DependencyResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resolver = _resolver_from(DEPENDENCIES_TEXT)

    def _run(self, candidates: tuple[str, ...]):
        """Create each candidate file, run the resolver, return (result, expected-paths)."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            project = root / "project"
            skill_dir = root / "skills" / "agentforce-voice-generate"
            for d in (home, project, skill_dir):
                d.mkdir(parents=True)

            def expand(candidate: str) -> Path:
                return Path(
                    candidate.replace("$SKILL_DIR", str(skill_dir))
                    .replace("$HOME", str(home))
                    .replace("$PWD", str(project))
                )

            for candidate in candidates:
                path = expand(candidate)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "---\nname: agentforce-generate\n---\n", encoding="utf-8"
                )
            env = os.environ.copy()
            env.update(HOME=str(home), PWD=str(project), SKILL_DIR=str(skill_dir))
            result = subprocess.run(
                ["bash", "-c", self.resolver],
                cwd=project,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            expected = {c: expand(c).resolve() for c in PRECEDENCE}
            found = (
                Path(result.stdout.strip()).resolve() if result.stdout.strip() else None
            )
            return result, found, expected

    def test_each_location_resolves_on_its_own(self):
        for candidate in PRECEDENCE:
            with self.subTest(candidate=candidate):
                result, found, expected = self._run((candidate,))
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(expected[candidate], found)

    def test_sibling_install_is_found_first(self):
        result, found, expected = self._run(PRECEDENCE)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(expected[SIBLING], found)

    def test_precedence_follows_documented_order(self):
        # Drop the highest-priority location one at a time; the next one wins.
        for i in range(len(PRECEDENCE)):
            present = PRECEDENCE[i:]
            with self.subTest(winner=present[0]):
                result, found, expected = self._run(present)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(expected[present[0]], found)

    def test_agents_paths_win_over_claude_paths(self):
        result, found, expected = self._run((HOME_AGENTS, PROJECT_CLAUDE))
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(expected[HOME_AGENTS], found)

    def test_missing_dependency_exits_one_and_prints_nothing(self):
        result, found, _expected = self._run(())
        self.assertEqual(1, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertIsNone(found)

    def test_skill_md_routes_phase_zero_to_dependencies_doc(self):
        self.assertIn("references/dependencies.md", SKILL_TEXT)
        phase0 = SKILL_TEXT.split("## Phase 0", 1)[1].split("\n## ", 1)[0]
        self.assertIn("references/dependencies.md", phase0)
        self.assertIn("agentforce-generate", phase0)


if __name__ == "__main__":
    unittest.main()
