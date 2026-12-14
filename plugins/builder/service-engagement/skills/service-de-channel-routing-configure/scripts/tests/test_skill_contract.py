#!/usr/bin/env python3
import unittest
from pathlib import Path


class ExistingAsaRouteTests(unittest.TestCase):
    def test_noop_revalidates_bot_user_and_active_version(self):
        skill_dir = Path(__file__).resolve().parents[2]
        skill = (skill_dir / "SKILL.md").read_text()
        self.assertIn("load `references/existing-routing.md` and follow it", skill)

        source = (skill_dir / "references" / "existing-routing.md").read_text()
        noop_contract = source.split(
            "## Identify the target from the id prefix", 1
        )[1].split("- **Other prefixes:**", 1)[0]

        self.assertIn("0Xx) sf data query", noop_contract)
        self.assertIn("BotUserId", noop_contract)
        self.assertIn("WHERE Status='Active'", noop_contract)
        self.assertIn("require a non-null `BotUserId`", noop_contract)
        self.assertIn(
            '{"ok":false,"kind":"asa-target-inactive"',
            noop_contract,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
