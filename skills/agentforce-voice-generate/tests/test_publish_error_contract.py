"""Self-heal: a publish-error fix that narrows the agent is never applied silently.

Every entry in references/publish-errors/ declares `auto_fix` and `narrows`, and
no entry may be both automatic and narrowing.

Run from the skill folder: python3 -m unittest discover tests -v
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ERRORS = Path(__file__).resolve().parents[1] / "references" / "publish-errors"


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    block = re.match(r"---\n(.*?)\n---\n", text, flags=re.S)
    assert block, f"{path.name}: no frontmatter"
    return dict(re.findall(r"(?m)^(\w+):[ \t]*(\S.*)$", block.group(1)))


class PublishErrorContractTest(unittest.TestCase):
    def setUp(self):
        self.entries = {p.name: frontmatter(p) for p in sorted(ERRORS.glob("E*.md"))}
        self.assertTrue(self.entries)

    def test_every_entry_declares_auto_fix_and_narrows(self):
        for name, fm in self.entries.items():
            with self.subTest(name):
                self.assertIn(fm.get("auto_fix"), ("true", "false"))
                self.assertIn(fm.get("narrows"), ("true", "false"))

    def test_no_automatic_fix_narrows_the_agent(self):
        for name, fm in self.entries.items():
            with self.subTest(name):
                self.assertFalse(fm["auto_fix"] == "true" and fm["narrows"] == "true")

    def test_locale_and_schema_fixes_are_narrowing(self):
        for prefix in ("E001", "E007"):
            fm = next(fm for name, fm in self.entries.items() if name.startswith(prefix))
            self.assertEqual(fm["narrows"], "true", prefix)


if __name__ == "__main__":
    unittest.main()
