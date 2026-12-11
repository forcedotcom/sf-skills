"""Keep the Persona to voice-adaptation handoff precedence-safe.

Every assertion reads this skill's own files. SKILL.md is a short router, so
contract text is checked against a corpus of SKILL.md plus the references it
delegates to; frontmatter checks read SKILL.md alone.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]


class PersonaHandoffContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        refs = SKILL_ROOT / "references"
        cls.skill = "\n\n".join(
            [cls.skill_md]
            + [
                (refs / name).read_text(encoding="utf-8")
                for name in (
                    "dependencies.md",
                    "encoding-model.md",
                    "persona-handoff.md",
                    "build-and-publish.md",
                    "patterns/README.md",
                )
            ]
        )
        cls.rubric = (SKILL_ROOT / "references" / "audit-rubric.md").read_text(
            encoding="utf-8"
        )
        cls.principles = (
            SKILL_ROOT / "references" / "voice-ux-principles.md"
        ).read_text(encoding="utf-8")
        cls.a08 = (
            SKILL_ROOT / "references" / "patterns" / "A08-tone-tags-and-expressivity.md"
        ).read_text(encoding="utf-8")
        cls.telephony = (
            SKILL_ROOT / "references" / "telephony-patterns.md"
        ).read_text(encoding="utf-8")
        cls.bundle = (
            SKILL_ROOT / "assets" / "rewrite-bundle.md"
        ).read_text(encoding="utf-8")
        cls.review = (
            SKILL_ROOT / "assets" / "v1-review-checklist.md"
        ).read_text(encoding="utf-8")
        patterns = SKILL_ROOT / "references" / "patterns"
        cls.patterns = {
            p.name[:3]: p.read_text(encoding="utf-8")
            for p in patterns.glob("[A-Z][0-9][0-9]-*.md")
        }
        cls.brief_template = (
            SKILL_ROOT / "assets" / "vocal-identity-brief.md"
        ).read_text(encoding="utf-8")

    def test_current_persona_skill_name_is_used(self):
        self.assertIn("`agentforce-persona-generate`", self.skill)
        self.assertIn("agentforce-persona-generate", self.skill_md.split("---", 2)[1])
        self.assertNotIn("sf-ai-agentforce-persona", self.skill)

    def test_completed_persona_is_optional_authoritative_input(self):
        self.assertIn("optional", self.skill.lower())
        self.assertIn("persona.md", self.skill)
        self.assertIn("authoritative character contract", self.skill)
        self.assertIn("persona_source_sha256", self.bundle)

    def test_character_constraints_have_explicit_precedence(self):
        for phrase in (
            "Never-Say",
            "immutable",
            "Lexicon",
            "Guardrails",
            "[review needed]",
        ):
            self.assertIn(phrase, self.skill)
        self.assertIn("Persona precedence", self.rubric)
        self.assertIn("Persona preservation", self.review)

    def test_layer_c_is_adaptation_not_persona_redesign(self):
        self.assertIn("derive these from Persona", self.skill)
        self.assertIn("2–4", self.skill)
        self.assertIn("4–6", self.skill)
        self.assertIn("character redesign", self.telephony.lower())

    def test_phrasebook_rule_is_consistent(self):
        # One rule everywhere: a 4–6 acknowledgment signature set, never the
        # same token in adjacent turns. The old 3–6 range must not come back.
        for name, text in (
            ("SKILL.md", self.skill),
            ("telephony-patterns.md", self.telephony),
            ("rewrite-bundle.md", self.bundle),
            ("audit-rubric.md", self.rubric),
            ("voice-ux-principles.md", self.principles),
        ):
            self.assertNotIn("3–6", text, name)
        self.assertIn("adjacent turns", self.telephony)
        self.assertIn("adjacent turns", self.bundle)

    def test_lexical_tone_flex_remains_in_persona(self):
        self.assertIn("Persona Tone Flex", self.principles)
        self.assertIn("Persona Tone Flex", self.a08)
        self.assertIn("does not redefine", self.a08)

    def test_positive_trigger_covers_spoken_configuration_requests(self):
        frontmatter = self.skill_md.split("---", 2)[1]
        for phrase in (
            "voice casting",
            "voice tuning",
            "prosody",
            "audio tags",
            "pronunciation",
            "STT bias",
            "`modality voice:`",
        ):
            self.assertIn(phrase, frontmatter)

    def test_external_setup_exclusion_preserves_in_script_scope(self):
        self.assertIn("external carrier", self.skill)
        self.assertIn("in-script `modality voice:`", self.skill)

    def test_boundary_statement_is_verbatim(self):
        self.assertIn(
            "`agentforce-persona-generate` decides who the agent is and what it "
            "would say. This skill "
            "decides what that character sounds like on a phone line and how it "
            "behaves in spoken time.",
            self.skill,
        )
        self.assertIn("never redefines the character", self.skill)

    def test_structured_handoff_is_consumed_and_hash_checked(self):
        self.assertIn("persona-handoff.json", self.skill)
        self.assertIn("source_persona.sha256", self.skill)
        self.assertIn("persona_handoff_status", self.skill)
        self.assertIn("persona_handoff_status", self.bundle)
        self.assertIn('owner: "voice-ux"', self.skill)

    def test_extraction_covers_voice_relevant_persona_fields(self):
        for field in (
            "Personification",
            "Negative Identity",
            "agent name",
            "radio-test",
            "Empathy",
            "Personality Intensity",
            "Humor",
            "Brevity intent",
            "Reading Level",
            "technical_explanation_framing",
        ):
            self.assertIn(field, self.skill, field)

    def test_vocal_identity_casting_and_impersonation_patterns_exist(self):
        for pid in ("H08", "H09", "Z05"):
            self.assertIn(pid, self.patterns, pid)
        self.assertIn("Phase 4b", self.skill)
        self.assertIn("deliberately ambiguous", self.patterns["H08"])
        self.assertIn("never infer it from the role", self.patterns["H08"])
        self.assertIn("Runner-up", self.brief_template)
        self.assertIn("Listener tier", self.brief_template)

    def test_audition_channel_is_a_recommendation_with_preview_caveat(self):
        h09 = self.patterns["H09"]
        self.assertIn("A real phone call is recommended", h09)
        self.assertIn("Preview is acceptable", h09)
        self.assertNotIn("Listen on a real phone call, not Builder Preview", h09)

    def test_supplied_casting_shortlist_is_accepted(self):
        # A shortlist built elsewhere fills H09 steps 1-2; this skill keeps 3-5.
        h09 = self.patterns["H09"]
        self.assertIn("supplied shortlist", h09)
        self.assertIn("designer-retained", h09)
        self.assertIn("Brief SHA at shortlisting", h09)
        self.assertIn("Shortlist source", self.brief_template)
        self.assertIn("Brief SHA at shortlisting", self.brief_template)
        self.assertIn("screening", self.brief_template)

    def test_audition_is_blind_to_shortlist_rationale(self):
        h09 = self.patterns["H09"]
        self.assertIn("neutral labels", h09)
        self.assertIn("random order", h09)
        self.assertIn("Label (A/B/C)", self.brief_template)

    def test_v3_stability_default_is_point_five(self):
        h03 = self.patterns["H03"]
        self.assertIn("**v3: 0.5**", h03)
        # The bundle emits the V2 block: persona_id, a pinned v3 model, stability.
        self.assertIn("persona_id:", self.bundle)
        self.assertIn('id: "eleven_v3_conversational"', self.bundle)
        self.assertIn("stability: 0.5", self.bundle)
        self.assertIn("one parameter at a time", h03)
        self.assertIn("`persona_id` is a voice, not a Persona", h03)

    def test_casting_is_in_scope(self):
        out_of_scope = self.skill_md.split("## What this skill does not do", 1)[1]
        out_of_scope = out_of_scope.split("## Before you call it done", 1)[0]
        self.assertNotIn("TTS voice casting", self.skill)
        self.assertIn("Casting the agent voice is in scope", out_of_scope)

    def test_no_unlabeled_hardcoded_register(self):
        # Warm-clinical survives only as a labeled illustration, never as a default.
        for pid, text in self.patterns.items():
            self.assertNotIn("Warm-clinical", text, pid)
            self.assertNotIn("warm-clinical", text, pid)
        self.assertNotIn("Warm-clinical", self.telephony)
        self.assertNotIn("warm-clinical", self.bundle)

    def test_voice_floors_flag_rather_than_override(self):
        a10 = self.patterns["A10"]
        self.assertIn("voice floor", a10)
        self.assertIn("Personal Assistant", a10)
        self.assertIn("[review needed]", a10)
        self.assertIn("Voice floors the Persona can't lower", self.skill)

    def test_v2_voice_format_is_canonical(self):
        # Templates and expected outputs never emit a live V1 (flat) key, as
        # a YAML line or as a markdown bullet ("- `voice_id`: ..."). V1
        # survives only as a marked legacy example in the pattern docs and in
        # fixture inputs, which are source agents and may be legacy.
        v1_key = re.compile(
            r"^\s*(?:[-*]\s+)?`?(voice_id|outbound_speed|outbound_stability|outbound_similarity|"
            r"outbound_style_exaggeration|outbound_filler_sentences|inbound_keywords|"
            r"inbound_filler_words_detection|pronunciation_dict)`?:",
            re.M,
        )
        fixtures = SKILL_ROOT / "tests" / "fixtures"
        targets = sorted((SKILL_ROOT / "assets").glob("*.md")) + sorted(
            p for p in fixtures.rglob("*") if p.is_file() and p.name != "input.agent"
        )
        self.assertTrue(any(p.parent.parent == fixtures for p in targets))
        for t in targets:
            m = v1_key.search(t.read_text(encoding="utf-8"))
            self.assertIsNone(m, f"{t.relative_to(SKILL_ROOT)}: {m and m.group(0)}")
        for stale in ("re-emit it in the flat", "flat stays canonical", "doc-ahead", "2.9.8"):
            self.assertNotIn(stale, self.skill)

    def test_format_mixing_lint_and_compile_errors_are_routed(self):
        self.assertIn("Z09", self.patterns)
        self.assertIn("voice-format-mixing", self.patterns["Z09"])
        e008 = SKILL_ROOT / "references" / "publish-errors" / "E008-voice-config-compile-errors.md"
        self.assertTrue(e008.is_file())
        e008_text = e008.read_text(encoding="utf-8")
        self.assertIn("voice-version-mixing", e008_text)
        self.assertIn("Both Voice schema versions were detected", e008_text)
        # Z09 is in the Z-class lint table, the compiled voice is checked in
        # Phase 7.5, and compile errors route to E008.
        self.assertIn("| Z09 |", self.skill)
        self.assertIn("--dump-voice", self.skill)
        self.assertIn("E008", self.skill)
        self.assertIn("Z09-voice-format-mixing.md", self.skill)
        self.assertIn("E008-voice-config-compile-errors.md", self.skill)
        self.assertTrue((SKILL_ROOT / "scripts" / "validate-agent.mjs").is_file())

    def test_persona_id_is_a_per_model_catalog_lookup(self):
        h09 = self.patterns["H09"]
        self.assertIn("persona_id", h09)
        self.assertIn("persona_id", self.brief_template)
        self.assertIn("Look up the `persona_id`", h09)


if __name__ == "__main__":
    unittest.main()
