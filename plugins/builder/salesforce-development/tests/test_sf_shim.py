"""Offline target-org parsing regressions; no Salesforce CLI is invoked."""

import sys
import unittest
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

sf_shim = import_module("sf_shim")


class TargetOrgTests(unittest.TestCase):
    def test_nested_case_substitutions_remain_visible_and_unclosed_inputs_stop(self):
        bodies = [
            "case x in @(one|two)) sf project deploy start -o dev ;; *) echo safe ;; esac",
            "case x in a) case y in b) sf project delete source -o dev ;; esac ;; esac",
        ]
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(
                    sf_shim.command_substitutions(f'echo "$({body})"'), [body]
                )
        for command in (
            "echo `unterminated",
            'echo "$(unterminated',
            'echo "unterminated',
        ):
            with self.subTest(command=command):
                self.assertEqual(sf_shim.command_substitutions(command), [])

    def test_quoted_and_escaped_aliases_remain_one_literal_target(self):
        flags = [
            '-o "My Org"',
            "-o 'My Org'",
            r"-o My\ Org",
            '--target-org "My Org"',
            '--target-org="My Org"',
        ]
        for verb in (
            "project deploy start",
            "project deploy quick",
            "project delete source",
        ):
            for flag in flags:
                with self.subTest(verb=verb, flag=flag):
                    scan = sf_shim.scan_sf(f"sf {verb} {flag}")
                    self.assertFalse(scan.unparsed)
                    self.assertEqual(len(scan.calls), 1)
                    self.assertEqual(
                        sf_shim.target_orgs(scan.calls[0].argv), (["My Org"], False)
                    )

    def test_ambiguous_and_nonliteral_targets_still_fail_closed(self):
        for args in (
            ["-o"],
            ["-o", ""],
            ["-o", "  "],
            ["-o", "$ORG"],
            ["-o", "`org`"],
            ["-o", "My\nOrg"],
            ["-o", "My\rOrg"],
            ["-o", "My\x00Org"],
            ["--target-org="],
        ):
            with self.subTest(args=args):
                self.assertEqual(
                    sf_shim.target_orgs(["sf", "project", "deploy", "start", *args]),
                    ([], True),
                )
        self.assertEqual(
            sf_shim.target_orgs(
                ["sf", "project", "deploy", "start", "-o", "a", "-o", "b"]
            ),
            (["a", "b"], False),
        )
        self.assertEqual(
            sf_shim.target_orgs(
                ["sf", "project", "deploy", "start", "-o", "a", "-o", "a"]
            ),
            (["a"], False),
        )


if __name__ == "__main__":
    unittest.main()
