#!/usr/bin/env python3
"""Check that Metadata API *Settings fields named in skills exist.

Skills tell agents to deploy org settings, either as a settings XML body
(``<OpportunitySettings xmlns="http://soap.sforce.com/2006/04/metadata">``
or a SOAP ``<met:metadata xsi:type="met:OpportunitySettings">`` block) or by
naming the field inline (``OpportunitySettings.enableOpportunityTeam``). A
field name that does not exist fails the deploy, so every such field is
checked against this skill's bundled reference in ``assets/metadata_api``
(the field table and the WSDL element list of the type's JSON file).

What is checked:

* direct child elements of a settings XML root (nested elements belong to
  sub-types and are not checked);
* ``<Type>Settings.<field>`` references in any skill file.

Not checked: settings types that have no file in the bundle, scratch org
definition JSON, and files under ``tests/`` directories (their fixtures use
fake fields on purpose).

The skills tree scanned is the one this copy of the skill sits in, so the
copy under ``plugins/`` checks the skills of its own plugin.

Run from the repo root:

    python3 -m unittest discover -s skills/platform-metadata-api-context-get/scripts/tests -t skills/platform-metadata-api-context-get/scripts/tests
"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
SKILLS_ROOT = SKILL_DIR.parent
REFERENCE_DIR = SKILL_DIR / "assets" / "metadata_api"

METADATA_DOCS = "https://developer.salesforce.com/docs/platform/api-metadata/references/meta-types/"

# Fields that the current Metadata API Developer Guide documents but the
# bundled reference does not list yet. Each entry names the page that was
# checked. Remove an entry once the bundle includes the field.
DOCUMENTED_FIELDS_MISSING_FROM_BUNDLE = {
    ("ConversationalIntelligenceSettings", "enableECICallScoring"):
        METADATA_DOCS + "metadata-conversationalintelligencesettings.html",
    ("CurrencySettings", "corporateCurrency"):
        METADATA_DOCS + "metadata-currencysettings.html",
    ("CurrencySettings", "currency"):
        METADATA_DOCS + "metadata-currencysettings.html",
    ("EventSettings", "enablePlatformTracing"):
        METADATA_DOCS + "metadata-eventsettings.html",
    ("IndustriesSettings", "enableLifeSciRecTypeRoutgPref"):
        METADATA_DOCS + "metadata-industriessettings.html",
    ("IndustriesSettings", "enableStoreCheck"):
        METADATA_DOCS + "metadata-industriessettings.html",
}

# Fields a skill uses that are in neither the bundled reference nor, as far as
# could be confirmed, the public guide. The owning skill should confirm each
# one. They are listed so the check can run on the rest of the repo meanwhile.
# The check does not require them to still be present.
KNOWN_UNRESOLVED = {
    ("AnalyticsSettings", "enableCdpBetaConnectors"):
        "Used by service-itsm-coexist-configure, which says it needs API 69.0. "
        "The bundled reference does not list it.",
    ("IncidentMgmtSettings", "enableITSMTeams"):
        "Used by service-itsm-coexist-configure. The bundled reference does not list it.",
    ("IndustriesSettings", "orgPreferenceEnabled"):
        "Not an IndustriesSettings field. nonprofit-fundraising-configure uses it "
        "for a Fundraising settings read; the owning skill should confirm the name.",
}

_DOTTED = re.compile(r"\b([A-Z][A-Za-z0-9]*Settings)\.([a-z][A-Za-z0-9]*)\b(?!-meta)")
_XML_ROOT = re.compile(
    r"<([A-Z][A-Za-z0-9]*Settings)\s+xmlns=[\"']http://soap\.sforce\.com/2006/04/metadata[\"']\s*>"
    r"|<(?:\w+:)?metadata\s[^<>]*?xsi:type=[\"'](?:\w+:)?([A-Z][A-Za-z0-9]*Settings)[\"'][^<>]*>"
)
_TAG = re.compile(r"<(/?)([A-Za-z_][\w.:-]*)[^<>]*?(/?)>")
_COMMENT = re.compile(r"<!--.*?-->", re.S)

_SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".zip", ".ico", ".pdf"}


def load_reference(reference_dir: Path = REFERENCE_DIR) -> dict:
    """Map each bundled *Settings type to the field names it documents."""
    types = {}
    for path in sorted(reference_dir.glob("*Settings.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        names = set(data.get("fields") or {})
        wsdl = data.get("wsdl_segment") or ""
        block = re.search(
            r'<xsd:complexType name="%s">(.*?)</xsd:complexType>' % re.escape(path.stem), wsdl, re.S
        )
        if block:
            names |= set(re.findall(r'<xsd:element name="([^"]+)"', block.group(1)))
        names.add("fullName")  # every metadata type inherits it
        types[path.stem] = names
    return types


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _xml_children(text: str, start: int, root: str):
    """Yield (name, offset) for direct children of the element opened at start."""
    stack = []
    for tag in _TAG.finditer(text, start):
        closing, name, self_closing = tag.groups()
        name = name.split(":")[-1]
        if closing:
            # A tag left open, such as a <CORP_CCY> template placeholder,
            # is closed by its parent's end tag.
            if name in stack:
                while stack.pop() != name:
                    pass
            elif name == root:
                return
            continue
        if not stack:
            yield name, tag.start()
        if not self_closing:
            stack.append(name)


def find_settings_fields(text: str):
    """Yield (type, field, line) for each settings field named in text."""
    for match in _DOTTED.finditer(text):
        yield match.group(1), match.group(2), _line(text, match.start())
    clean = _COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    for match in _XML_ROOT.finditer(clean):
        if match.group(1):
            root = match.group(1)
            settings_type = root
        else:
            root = "metadata"
            settings_type = match.group(2)
        for name, offset in _xml_children(clean, match.end(), root):
            yield settings_type, name, _line(clean, offset)


def skill_files(skills_root: Path = SKILLS_ROOT):
    for path in sorted(skills_root.rglob("*")):
        if not path.is_file() or path.suffix.lower() in _SKIP_SUFFIXES:
            continue
        relative = path.relative_to(skills_root)
        if relative.parts[0] == SKILL_DIR.name or "tests" in relative.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if "Settings" in text:
            yield relative, text


def unknown_fields(types: dict, skills_root: Path = SKILLS_ROOT) -> list[str]:
    problems = []
    for relative, text in skill_files(skills_root):
        for settings_type, field, line in find_settings_fields(text):
            key = (settings_type, field)
            if settings_type not in types or field in types[settings_type]:
                continue
            if key in DOCUMENTED_FIELDS_MISSING_FROM_BUNDLE or key in KNOWN_UNRESOLVED:
                continue
            problems.append(f"{relative}:{line}: {settings_type}.{field}")
    return problems


class ExtractionTests(unittest.TestCase):
    def fields(self, text: str) -> list[tuple[str, str]]:
        return [(t, f) for t, f, _ in find_settings_fields(text)]

    def test_dotted_reference(self):
        self.assertEqual(
            self.fields("Enable `OpportunitySettings.enableOpportunityTeam` first."),
            [("OpportunitySettings", "enableOpportunityTeam")],
        )

    def test_settings_file_name_is_not_a_field(self):
        self.assertEqual(self.fields("Deploy CaseSettings.settings-meta.xml"), [])

    def test_settings_xml_direct_children_only(self):
        xml = (
            '<CurrencySettings xmlns="http://soap.sforce.com/2006/04/metadata">\n'
            "    <enableMultiCurrency>true</enableMultiCurrency>\n"
            "    <currency>\n"
            "        <isoCode>EUR</isoCode>\n"
            "    </currency>\n"
            "</CurrencySettings>\n"
            "<after>ignored</after>\n"
        )
        self.assertEqual(
            self.fields(xml),
            [("CurrencySettings", "enableMultiCurrency"), ("CurrencySettings", "currency")],
        )

    def test_placeholder_inside_element_does_not_hide_later_fields(self):
        xml = (
            '<CurrencySettings xmlns="http://soap.sforce.com/2006/04/metadata">\n'
            "    <corporateCurrency><CORP_CCY></corporateCurrency>\n"
            "    <currency><isoCode><CORP_CCY></isoCode></currency>\n"
            "</CurrencySettings>\n"
        )
        self.assertEqual(
            self.fields(xml),
            [("CurrencySettings", "corporateCurrency"), ("CurrencySettings", "currency")],
        )

    def test_soap_update_metadata_block(self):
        xml = (
            "<met:metadata xsi:type='met:OpportunitySettings' "
            "xmlns:xsi='http://www.w3.org/2001/XMLSchema-instance'>\n"
            "  <met:fullName>Opportunity</met:fullName>\n"
            "  <met:enableOpportunityTeam>true</met:enableOpportunityTeam>\n"
            "</met:metadata>\n"
        )
        self.assertEqual(
            self.fields(xml),
            [("OpportunitySettings", "fullName"), ("OpportunitySettings", "enableOpportunityTeam")],
        )

    def test_commented_out_element_is_ignored(self):
        xml = (
            '<EventSettings xmlns="http://soap.sforce.com/2006/04/metadata">\n'
            "    <!-- <notAField>true</notAField> -->\n"
            "    <enableStreamingApi>true</enableStreamingApi>\n"
            "</EventSettings>\n"
        )
        self.assertEqual(self.fields(xml), [("EventSettings", "enableStreamingApi")])

    def test_unknown_field_is_reported_with_location(self):
        types = {"OpportunitySettings": {"enableOpportunityTeam", "fullName"}}
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "sample-skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "Intro\nSet `OpportunitySettings.enableMadeUpThing` and "
                "`OpportunitySettings.enableOpportunityTeam`.\n",
                encoding="utf-8",
            )
            fixtures = skill / "scripts" / "tests"
            fixtures.mkdir(parents=True)
            (fixtures / "fixture.md").write_text("OpportunitySettings.fakeFixture", encoding="utf-8")
            problems = unknown_fields(types, Path(tmp))
        self.assertEqual(problems, ["sample-skill/SKILL.md:2: OpportunitySettings.enableMadeUpThing"])


class SkillSettingsFieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.types = load_reference()

    def test_reference_is_bundled(self):
        self.assertIn("OpportunitySettings", self.types)
        self.assertIn("enableOpportunityTeam", self.types["OpportunitySettings"])

    def test_settings_fields_named_in_skills_exist(self):
        problems = unknown_fields(self.types)
        self.assertEqual(
            problems,
            [],
            "Settings fields not found in platform-metadata-api-context-get/assets/metadata_api.\n"
            "Fix the skill, or, if the current Metadata API Developer Guide documents the field, "
            "add it to DOCUMENTED_FIELDS_MISSING_FROM_BUNDLE with the page you checked:\n  "
            + "\n  ".join(problems),
        )

    def test_allow_list_entries_are_still_missing_from_bundle(self):
        for (settings_type, field), source in DOCUMENTED_FIELDS_MISSING_FROM_BUNDLE.items():
            with self.subTest(field=f"{settings_type}.{field}"):
                self.assertTrue(source.startswith(METADATA_DOCS))
                self.assertIn(settings_type, self.types)
                self.assertNotIn(field, self.types[settings_type], "now bundled; remove the entry")


if __name__ == "__main__":
    unittest.main()
