"""Behavior proofs for scripts/lint-dialog.py using fictional dialogs.

Run from the skill folder: python3 -m unittest discover tests -v
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "lint-dialog.py"

spec = importlib.util.spec_from_file_location("lint_dialog", SCRIPT)
lint_dialog = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = lint_dialog
spec.loader.exec_module(lint_dialog)

HEADER = "Acknowledgment set: Got it · Okay · Right · Sure\n\n"
WELCOME = "AGENT: Hi, you're through to Fictional Clinic. I can help with bookings. What can I do for you?  ‹17w ~7s›\n"


def bundle(body: str, close: bool = True) -> str:
    text = HEADER + "### D01 · Fictional booking\n\n```dialog\n" + WELCOME + body
    return text + ("```\n" if close else "")


def lint_text(text: str):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bundle.md"
        path.write_text(text, encoding="utf-8")
        return lint_dialog.lint_file(path)


def rules(findings, rule):
    return [f for f in findings if f.rule == rule]


class AudioTagTest(unittest.TestCase):
    def test_leading_audio_tag_does_not_hide_a_long_turn(self):
        long_turn = "[calm] " + " ".join(["word"] * 70) + "."
        count, findings = lint_text(bundle(
            "CALLER: I need a booking.\n"
            f"AGENT: {long_turn}  ‹70w ~28s›\n"
        ))
        self.assertEqual(count, 1)
        self.assertTrue(rules(findings, "turn-length"), "a 70-word turn after [calm] must be measured")

    def test_audio_tag_does_not_hide_an_unowned_placeholder(self):
        count, findings = lint_text(bundle(
            "CALLER: How long do refunds take?\n"
            "AGENT: [reassuring] Refunds arrive within {{refund_window}}.  ‹6w ~2s›\n"
        ))
        self.assertTrue(rules(findings, "placeholder"))

    def test_audio_tag_is_flagged_as_notation_not_overlap(self):
        count, findings = lint_text(bundle(
            "CALLER: Tuesday works.\n"
            "AGENT: [warm] Got it, Tuesday it is.  ‹5w ~2s›\n"
            "CALLER: Thanks.\n"
        ))
        self.assertEqual([f for f in findings if "overlap" in f.detail], [])
        tagged = [f for f in rules(findings, "notation") if "audio tag" in f.detail]
        self.assertEqual(len(tagged), 1)
        self.assertIn("↳ prosody: tone warm", tagged[0].detail)
        self.assertEqual([f for f in findings if "stale" in f.detail], [], "the tag must not be counted as a word")

    def test_capitalized_bracket_is_an_overlap_not_a_tag(self):
        count, findings = lint_text(bundle(
            "CALLER: I'd like to book.\n"
            "AGENT: Sure. The earliest slot is [Tuesday at five-thirty.  ‹3w ~1s›\n"
            "CALLER: Thanks.\n"
        ))
        self.assertTrue([f for f in findings if "overlap" in f.detail])
        self.assertEqual([f for f in findings if "audio tag" in f.detail], [])

    def test_prosody_note_is_clean(self):
        count, findings = lint_text(bundle(
            "CALLER: Tuesday works.\n"
            "AGENT: Got it, Tuesday it is.  ‹4w ~2s›\n"
            "  ↳ prosody: tone warm\n"
            "CALLER: Thanks.\n"
        ))
        self.assertEqual(rules(findings, "notation"), [])


class OverlapTest(unittest.TestCase):
    def test_real_overlap_with_marked_caller_line_is_clean(self):
        count, findings = lint_text(bundle(
            "CALLER: I'd like to book.\n"
            "AGENT: Sure. The earliest slot is Tuesday at [ five-thirty, or  ‹6w ~2s›\n"
            "CALLER: [ Tuesday's fine.\n"
        ))
        overlap = [f for f in findings if "overlap" in f.detail]
        self.assertEqual(overlap, [])

    def test_overlap_without_marked_caller_line_is_reported(self):
        count, findings = lint_text(bundle(
            "CALLER: I'd like to book.\n"
            "AGENT: Sure. The earliest slot is Tuesday at [ five-thirty, or  ‹6w ~2s›\n"
            "CALLER: Tuesday's fine.\n"
        ))
        self.assertTrue([f for f in findings if "overlap" in f.detail])


class FenceTest(unittest.TestCase):
    def test_unterminated_dialog_is_linted_and_reported(self):
        long_turn = " ".join(["word"] * 70) + "."
        count, findings = lint_text(bundle(
            "CALLER: I need a booking.\n"
            f"AGENT: {long_turn}  ‹70w ~28s›\n",
            close=False,
        ))
        self.assertEqual(count, 1, "an unclosed dialog must still be linted")
        self.assertTrue([f for f in findings if "never closed" in f.detail])
        self.assertTrue(rules(findings, "turn-length"))

    def test_closed_dialog_has_no_fence_finding(self):
        count, findings = lint_text(bundle("CALLER: Thanks.\n"))
        self.assertFalse([f for f in findings if "never closed" in f.detail])

    def test_cli_exit_code_reflects_unterminated_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bundle.md"
            path.write_text(bundle("CALLER: Thanks.\n", close=False), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("never closed", result.stdout)


def raw_bundle(body: str) -> str:
    return HEADER + "### D01 · Fictional opening\n\n```dialog\n" + body + "```\n"


SYS_LINE = "SYS: Thanks for calling Fictional Clinic. This call may be recorded.\n⟨handover 0.8s⟩\n"


class TwoLayerOpeningTest(unittest.TestCase):
    def test_agent_layer_over_18_words_after_sys_is_reported(self):
        count, findings = lint_text(raw_bundle(SYS_LINE + WELCOME))  # 17 words: clean
        self.assertFalse(rules(findings, "welcome"))
        long_welcome = ("AGENT: Hi, you're through to Fictional Clinic, the AI assistant. "
                        "I can help with bookings and changes. What can I do for you?  ‹21w ~8s›\n")
        count, findings = lint_text(raw_bundle(SYS_LINE + long_welcome))
        self.assertEqual(len(rules(findings, "welcome")), 1)

    def test_same_welcome_without_sys_uses_the_35_word_cap(self):
        long_welcome = ("AGENT: Hi, you're through to Fictional Clinic, the AI assistant. "
                        "I can help with bookings and changes. What can I do for you?  ‹21w ~8s›\n")
        count, findings = lint_text(raw_bundle(long_welcome))
        self.assertFalse(rules(findings, "welcome"))


class EllipsisTest(unittest.TestCase):
    def test_one_ellipsis_is_clean(self):
        count, findings = lint_text(bundle(
            "CALLER: Is Tuesday free?\n"
            "AGENT: Tuesday… yes, at ten.  ‹4w ~2s›\n"
        ))
        self.assertFalse(rules(findings, "ellipsis"))

    def test_two_ellipses_are_reported(self):
        count, findings = lint_text(bundle(
            "CALLER: Is Tuesday free?\n"
            "AGENT: Tuesday… yes… at ten.  ‹4w ~2s›\n"
        ))
        self.assertEqual(len(rules(findings, "ellipsis")), 1)

    def test_three_dots_are_reported(self):
        count, findings = lint_text(bundle(
            "CALLER: Is Tuesday free?\n"
            "AGENT: Tuesday... yes, at ten.  ‹4w ~2s›\n"
        ))
        self.assertEqual(len(rules(findings, "ellipsis")), 1)


class DiscourseMarkerTest(unittest.TestCase):
    def test_one_word_opener_does_not_count_as_a_sentence(self):
        count, findings = lint_text(bundle(
            "CALLER: agent\n"
            "AGENT: Sure. I can often sort it out right here. What's it about?  ‹12w ~5s›\n"
        ))
        self.assertFalse(rules(findings, "turn-length"))

    def test_three_full_sentences_are_still_reported(self):
        count, findings = lint_text(bundle(
            "CALLER: agent\n"
            "AGENT: I can help. I can often sort it out here. What's it about?  ‹13w ~5s›\n"
        ))
        self.assertEqual(len(rules(findings, "turn-length")), 1)


class ListTest(unittest.TestCase):
    def test_prose_with_commas_and_a_clause_is_not_a_list(self):
        count, findings = lint_text(bundle(
            "CALLER: Can you find my order?\n"
            "AGENT: Got it, thanks, I found it and booked it.  ‹9w ~4s›\n"
        ))
        self.assertFalse(rules(findings, "list"))

    def test_opening_acknowledgment_is_not_a_list_item(self):
        count, findings = lint_text(bundle(
            "CALLER: Which days are free?\n"
            "AGENT: Sure, Tuesday, Wednesday, or Friday.  ‹5w ~2s›\n"
        ))
        self.assertFalse(rules(findings, "list"))

    def test_four_spoken_items_are_still_reported(self):
        count, findings = lint_text(bundle(
            "CALLER: Which days are free?\n"
            "AGENT: We have Monday, Tuesday, Wednesday, or Friday.  ‹7w ~3s›\n"
        ))
        self.assertEqual(len(rules(findings, "list")), 1)

    def test_four_items_after_an_acknowledgment_are_still_reported(self):
        count, findings = lint_text(bundle(
            "CALLER: Which days are free?\n"
            "AGENT: Sure, Monday, Tuesday, Wednesday, or Friday.  ‹6w ~2s›\n"
        ))
        self.assertEqual(len(rules(findings, "list")), 1)


FIXTURE_14 = SKILL_ROOT / "tests" / "fixtures" / "14-design-from-requirements"


class Fixture14Test(unittest.TestCase):
    """The lint expectations stated in fixture 14's notes.md."""

    def test_expected_dialogs_lint_clean(self):
        count, findings = lint_dialog.lint_file(FIXTURE_14 / "expected-dialogs.md")
        self.assertEqual(count, 9)
        self.assertEqual([str(f) for f in findings], [])

    def test_seeded_bad_gives_exactly_the_five_seeded_findings(self):
        count, findings = lint_dialog.lint_file(FIXTURE_14 / "seeded-bad.md")
        self.assertEqual(count, 2)
        got = sorted((f.dialog, f.rule) for f in findings)
        self.assertEqual(got, sorted([
            ("D01", "question"), ("D01", "list"), ("D01", "ack"), ("D01", "commitment"),
            ("D02", "question"),
        ]))


if __name__ == "__main__":
    unittest.main()
