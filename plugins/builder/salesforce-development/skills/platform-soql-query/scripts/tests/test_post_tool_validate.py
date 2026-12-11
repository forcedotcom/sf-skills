#!/usr/bin/env python3
"""Tests for platform-soql-query/scripts/post-tool-validate.py.

Each rule has two kinds of cases:

* must flag: a small known-bad query the rule exists to catch, so a rule
  that silently stops matching fails here.
* must not flag: valid SOQL that looks like a defect to a naive text match
  (comment markers or brackets inside a string literal, a bind variable
  LIMIT, an ordinary 15- or 18-letter word in a filter).

The script name has hyphens, so it is loaded by path.

Run from the repo root:

    python3 -m unittest discover -s skills/platform-soql-query/scripts/tests -t skills/platform-soql-query/scripts/tests
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "post-tool-validate.py"
_spec = importlib.util.spec_from_file_location("post_tool_validate", _SCRIPT)
ptv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ptv)

ASSETS_DIR = _SCRIPT.parents[1] / "assets"


def check(query: str) -> dict:
    return ptv.validate_soql_static(query)


def messages(result: dict) -> list[str]:
    return [issue["message"] for issue in result["issues"]]


class CommentAndLiteralTests(unittest.TestCase):
    def test_double_slash_inside_literal_keeps_limit(self):
        result = check("SELECT Id FROM Account WHERE Website = 'https://example.com' LIMIT 10")
        self.assertTrue(result["has_limit"])
        self.assertNotIn("Unbalanced parentheses", messages(result))

    def test_double_dash_inside_literal_keeps_where(self):
        result = check("SELECT Id FROM Account WHERE Name = 'Acme -- West' LIMIT 10")
        self.assertTrue(result["has_where_clause"])
        self.assertTrue(result["has_limit"])

    def test_bracket_inside_literal_is_not_unbalanced(self):
        result = check("SELECT Id FROM Case WHERE Subject = 'Login fails :(' LIMIT 10")
        self.assertNotIn("Unbalanced parentheses", messages(result))

    def test_double_equals_inside_literal_is_not_an_operator(self):
        result = check("SELECT Id FROM Case WHERE Subject = 'a == b' LIMIT 10")
        self.assertNotIn('Invalid operator "==" - use "=" in SOQL', messages(result))

    def test_escaped_quote_inside_literal(self):
        result = check("SELECT Id FROM Account WHERE Name = 'O\\'Brien (UK)' LIMIT 10")
        self.assertNotIn("Unbalanced parentheses", messages(result))
        self.assertTrue(result["has_limit"])

    def test_keywords_inside_literal_do_not_count(self):
        result = check("SELECT Id FROM Account WHERE Name = 'x' AND Description = 'LIMIT 5 ORDER BY'")
        self.assertFalse(result["has_limit"])
        self.assertFalse(result["has_order_by"])

    def test_comments_are_still_ignored(self):
        query = (
            "/* WHERE LIMIT 5 ( */\n"
            "-- WHERE (\n"
            "// LIMIT 5 (\n"
            "SELECT Id FROM Account\n"
        )
        result = check(query)
        self.assertFalse(result["has_where_clause"])
        self.assertFalse(result["has_limit"])
        self.assertNotIn("Unbalanced parentheses", messages(result))

    def test_unbalanced_parentheses_outside_literal_flagged(self):
        result = check("SELECT Id FROM Account WHERE (Name = 'Acme' LIMIT 10")
        self.assertIn("Unbalanced parentheses", messages(result))

    def test_double_equals_outside_literal_flagged(self):
        result = check("SELECT Id FROM Account WHERE Name == 'Acme' LIMIT 10")
        self.assertIn('Invalid operator "==" - use "=" in SOQL', messages(result))


class LimitTests(unittest.TestCase):
    def test_numeric_limit(self):
        self.assertTrue(check("SELECT Id FROM Account LIMIT 200")["has_limit"])

    def test_bind_variable_limit(self):
        self.assertTrue(check("SELECT Id FROM Account WHERE Name = :name LIMIT :maxRows")["has_limit"])

    def test_missing_limit_flagged(self):
        self.assertFalse(check("SELECT Id FROM Account WHERE Name = 'Acme'")["has_limit"])


class HardcodedIdTests(unittest.TestCase):
    def test_15_character_id_flagged(self):
        self.assertTrue(check("SELECT Id FROM Account WHERE Id = '001xx000003DGb2' LIMIT 1")["has_hardcoded_ids"])

    def test_18_character_id_flagged(self):
        self.assertTrue(check("SELECT Id FROM Account WHERE Id = '001xx000003DGb2AAG' LIMIT 1")["has_hardcoded_ids"])

    def test_18_character_id_in_list_flagged(self):
        query = "SELECT Id FROM Contact WHERE AccountId IN ('001xx000003DGb2AAG', '001xx000003DGb3AAG') LIMIT 5"
        self.assertTrue(check(query)["has_hardcoded_ids"])

    def test_18_letter_word_not_flagged(self):
        query = "SELECT Id FROM Account WHERE Industry = 'Telecommunications' LIMIT 10"
        self.assertFalse(check(query)["has_hardcoded_ids"])

    def test_15_letter_word_not_flagged(self):
        query = "SELECT Id FROM Account WHERE Industry = 'Pharmaceuticals' LIMIT 10"
        self.assertFalse(check(query)["has_hardcoded_ids"])

    def test_18_character_with_wrong_case_suffix_not_flagged(self):
        # Same first 15 characters as a real ID, but the last 3 do not encode
        # their capitalization, so it is not a valid 18-character ID.
        query = "SELECT Id FROM Account WHERE AccountNumber = '001xx000003DGb2ZZZ' LIMIT 1"
        self.assertFalse(check(query)["has_hardcoded_ids"])


class IndexedFieldTests(unittest.TestCase):
    def test_system_modstamp_counts_as_indexed(self):
        result = check("SELECT Id FROM Account WHERE SystemModstamp > YESTERDAY LIMIT 10")
        self.assertTrue(result["uses_indexed_fields"])

    def test_last_modified_date_is_not_indexed(self):
        result = check("SELECT Id FROM Account WHERE LastModifiedDate > YESTERDAY LIMIT 10")
        self.assertFalse(result["uses_indexed_fields"])

    def test_created_date_counts_as_indexed(self):
        result = check("SELECT Id FROM Account WHERE CreatedDate = TODAY LIMIT 10")
        self.assertTrue(result["uses_indexed_fields"])


class HookOutputTests(unittest.TestCase):
    def run_file(self, text: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.soql"
            path.write_text(text, encoding="utf-8")
            result = ptv.validate_soql_file(str(path))
        self.assertTrue(result["continue"])
        return result.get("output", "")

    def test_output_has_no_live_plan_placeholder(self):
        output = self.run_file("SELECT Id FROM Account WHERE Id = :recordId LIMIT 1\n")
        self.assertIn("SOQL Validation: sample.soql", output)
        self.assertNotIn("No org connected", output)
        self.assertNotIn("Live Query Plan", output)

    def test_output_is_json_serialisable(self):
        output = self.run_file("SELECT Id FROM Account\n")
        json.dumps({"output": output})


class SkillAssetTests(unittest.TestCase):
    """The skill's own example files must not report syntax defects."""

    def test_assets_have_no_syntax_issues(self):
        files = sorted(ASSETS_DIR.glob("*.soql"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(asset=path.name):
                result = check(path.read_text(encoding="utf-8"))
                self.assertEqual(messages(result), [])


if __name__ == "__main__":
    unittest.main()
