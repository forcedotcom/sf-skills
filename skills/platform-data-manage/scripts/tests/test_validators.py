#!/usr/bin/env python3
"""Tests for platform-data-manage/scripts/validate_data_operation.py and soql_validator.py.

Two kinds of checks:

* The skill's own assets (``assets/``) are the patterns the skill tells agents
  to copy, so the validator must not report a defect that isn't there.
* Negative controls: a small known-bad input for each rule must be reported,
  so a rule that silently stops matching fails here.

Run from the repo root:

    python3 -m unittest discover -s skills/platform-data-manage/scripts/tests -t skills/platform-data-manage/scripts/tests
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = SCRIPTS_DIR.parent / "assets"
sys.path.insert(0, str(SCRIPTS_DIR))

from soql_validator import SOQLValidator  # noqa: E402
from validate_data_operation import DataOperationValidator  # noqa: E402

HARDCODED_ID_MESSAGES = {"Hardcoded Salesforce ID found", "Hardcoded record IDs found"}


def validate_text(text: str, suffix: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"sample{suffix}"
        path.write_text(text, encoding="utf-8")
        result = DataOperationValidator(str(path)).validate()
    assert result is not None
    return result


def messages(result: dict) -> list[str]:
    return [issue["message"] for issue in result["issues"]]


def category(result: dict, name: str) -> int:
    return result["categories"][name]["score"]


class ShippedAssetsTest(unittest.TestCase):
    """The skill's own assets should not trip rules they don't break."""

    def assets(self):
        files = sorted(p for p in ASSETS_DIR.rglob("*") if p.is_file())
        self.assertTrue(files, f"no assets found under {ASSETS_DIR}")
        return files

    def test_every_asset_is_validated(self):
        for path in self.assets():
            with self.subTest(asset=path.name):
                result = DataOperationValidator(str(path)).validate()
                self.assertIsNotNone(result)
                self.assertEqual(result["max_score"], 130)

    def test_no_asset_reports_a_hardcoded_id(self):
        # Field-name literals such as 'NumberOfEmployees' (17 chars) are not
        # record IDs; IDs are exactly 15 or 18 characters.
        for path in self.assets():
            with self.subTest(asset=path.name):
                result = DataOperationValidator(str(path)).validate()
                self.assertFalse(HARDCODED_ID_MESSAGES & set(messages(result)))

    def test_comment_in_loop_is_not_dml(self):
        path = ASSETS_DIR / "bulk" / "bulk-upsert-external-id.apex"
        result = DataOperationValidator(str(path)).validate()
        self.assertNotIn("DML operation inside for loop", messages(result))

    def test_csv_and_json_assets_have_full_data_integrity(self):
        for path in self.assets():
            if path.suffix not in (".csv", ".json"):
                continue
            with self.subTest(asset=path.name):
                result = DataOperationValidator(str(path)).validate()
                self.assertEqual(category(result, "Data Integrity"), 20, messages(result))


class ApexRulesTest(unittest.TestCase):
    def test_18_char_id_literal_is_reported(self):
        result = validate_text("Account a = [SELECT Id FROM Account WHERE Id = '001000000000001AAA'];", ".apex")
        self.assertIn("Hardcoded Salesforce ID found", messages(result))

    def test_15_char_id_literal_is_reported(self):
        result = validate_text("Id ownerId = '005000000000001';", ".apex")
        self.assertIn("Hardcoded Salesforce ID found", messages(result))

    def test_17_char_literal_is_not_an_id(self):
        result = validate_text("String f = 'NumberOfEmployees';", ".apex")
        self.assertNotIn("Hardcoded Salesforce ID found", messages(result))

    def test_soql_in_loop_is_reported(self):
        code = "for (Integer i = 0; i < 10; i++) {\n    List<Account> a = [SELECT Id FROM Account];\n}\n"
        self.assertIn("SOQL query inside for loop (N+1 pattern)", messages(validate_text(code, ".apex")))

    def test_dml_in_loop_is_reported(self):
        code = "for (Account a : accounts) {\n    update a;\n}\n"
        self.assertIn("DML operation inside for loop", messages(validate_text(code, ".apex")))

    def test_commented_out_dml_in_loop_is_not_reported(self):
        code = "for (Account a : accounts) {\n    // update the name before insert later\n    a.Name = 'x';\n}\n"
        self.assertNotIn("DML operation inside for loop", messages(validate_text(code, ".apex")))

    def test_dml_after_string_with_slashes_is_still_reported(self):
        code = "for (Account a : accounts) {\n    a.Website = 'https://example.com';\n    update a;\n}\n"
        self.assertIn("DML operation inside for loop", messages(validate_text(code, ".apex")))

    def test_ssn_in_test_data_is_reported(self):
        code = "// header\nContact c = new Contact(LastName = 'Doe', Description = '123-45-6789');\n"
        self.assertIn("SSN pattern detected", messages(validate_text(code, ".apex")))

    def test_select_star_is_reported(self):
        code = "List<Account> a = [SELECT * FROM Account];"
        self.assertIn("SELECT * is not valid in SOQL", messages(validate_text(code, ".apex")))

    def test_missing_cleanup_is_reported(self):
        result = validate_text("// header\ninsert new Account(Name = 'x');\n", ".apex")
        self.assertIn("No cleanup mechanism found", messages(result))


class CsvRulesTest(unittest.TestCase):
    def test_header_only_has_no_data_rows(self):
        self.assertIn("CSV file has no data rows", messages(validate_text("Name,Industry\n", ".csv")))

    def test_inconsistent_column_count_is_reported(self):
        result = validate_text("Name,Industry\nAcme,Tech\nGlobex\n", ".csv")
        self.assertIn("Inconsistent column count on line 3", messages(result))

    def test_ssn_is_reported(self):
        result = validate_text("Name,Tax_Id__c\nAcme,123-45-6789\n", ".csv")
        self.assertIn("SSN pattern on line 2", messages(result))


class JsonRulesTest(unittest.TestCase):
    def test_invalid_json_loses_all_integrity_points(self):
        result = validate_text("{not json", ".json")
        self.assertEqual(category(result, "Data Integrity"), 0)

    def test_missing_records_array_is_reported(self):
        self.assertIn('Missing "records" array', messages(validate_text('{"items": []}', ".json")))

    def test_record_without_attributes_is_reported(self):
        result = validate_text('{"records": [{"Name": "Acme"}]}', ".json")
        self.assertIn('Record 1 missing "attributes"', messages(result))

    def test_record_without_type_or_reference_is_reported(self):
        result = validate_text('{"records": [{"attributes": {}, "Name": "Acme"}]}', ".json")
        self.assertIn("Record 1 missing object type", messages(result))
        self.assertIn("Record 1 missing referenceId", messages(result))


class SoqlFileRulesTest(unittest.TestCase):
    def test_unbounded_query_loses_points(self):
        result = validate_text("-- all accounts\nSELECT Id FROM Account\n", ".soql")
        self.assertIn("Missing WHERE clause", messages(result))
        self.assertIn("Missing LIMIT clause", messages(result))

    def test_hardcoded_id_in_soql_is_reported(self):
        result = validate_text("-- one account\nSELECT Id FROM Account WHERE Id = '001000000000001AAA' LIMIT 1\n", ".soql")
        self.assertIn("Hardcoded record IDs found", messages(result))


class UnsupportedInputTest(unittest.TestCase):
    def test_unknown_extension_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.txt"
            path.write_text("SELECT Id FROM Account", encoding="utf-8")
            self.assertIsNone(DataOperationValidator(str(path)).validate())

    def test_missing_file_returns_none(self):
        self.assertIsNone(DataOperationValidator("/nonexistent/file.apex").validate())


class SoqlValidatorTest(unittest.TestCase):
    def errors(self, soql: str) -> list[str]:
        result = SOQLValidator(soql).validate()
        return [i["message"] for i in result["issues"] if i["severity"] == "error"]

    def test_selective_bounded_query_is_valid(self):
        result = SOQLValidator("SELECT Id, Name FROM Opportunity WHERE OwnerId = :uid LIMIT 200").validate()
        self.assertTrue(result["is_valid"])
        self.assertTrue(result["has_where_clause"])
        self.assertTrue(result["has_limit"])
        self.assertTrue(result["uses_indexed_fields"])

    def test_select_without_from_is_invalid(self):
        self.assertIn("SELECT statement missing FROM clause", self.errors("SELECT Id, Name"))

    def test_double_equals_is_invalid(self):
        self.assertIn('Invalid operator "==" - use "=" in SOQL',
                      self.errors("SELECT Id FROM Account WHERE Name == 'Acme'"))

    def test_select_star_is_invalid(self):
        self.assertIn("SELECT * is not valid in SOQL - specify field names",
                      self.errors("SELECT * FROM Account"))

    def test_unbalanced_parentheses_are_invalid(self):
        self.assertIn("Unbalanced parentheses: 1 open, 0 close",
                      self.errors("SELECT Id, (SELECT Id FROM Contacts FROM Account"))

    def test_typeof_without_end_is_invalid(self):
        self.assertIn("TYPEOF expression missing END keyword",
                      self.errors("SELECT TYPEOF What WHEN Account THEN Name FROM Task"))

    def test_hardcoded_id_is_flagged(self):
        result = SOQLValidator("SELECT Id FROM Account WHERE Id = '001000000000001' LIMIT 1").validate()
        self.assertTrue(result["has_hardcoded_ids"])

    def test_double_quoted_string_is_warned(self):
        result = SOQLValidator('SELECT Id FROM Account WHERE Name = "Acme" LIMIT 1').validate()
        warnings = [i["message"] for i in result["issues"] if i["severity"] == "warning"]
        self.assertIn("Use single quotes for string literals in SOQL", warnings)


if __name__ == "__main__":
    unittest.main()
