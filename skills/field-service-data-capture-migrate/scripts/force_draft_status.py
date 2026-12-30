#!/usr/bin/env python3
"""Force the top-level <status> of a Flow file to Draft, in place.

Usage: force_draft_status.py <flow-file>

The root's own namespace is used for the lookup (Metadata-API files are
namespaced, but json_to_flow_xml.py writes none). Looking up only the namespaced
tag would miss an un-namespaced <status>Active</status> and append a second
<status>, leaving the flow Active and the XML invalid.
"""
import sys
import xml.etree.ElementTree as ET
from xml.parsers import expat

try:  # hardened parser when available; the skill must still run on a stock python3
    from defusedxml.ElementTree import parse as _safe_parse
except ImportError:
    _safe_parse = None


def _reject_dtd(*_args):
    raise ValueError("refusing to parse XML with a DOCTYPE/ENTITY declaration")


def _parse(path: str):
    if _safe_parse is not None:
        return _safe_parse(path)
    # Flow metadata never has a DTD. Expat decodes the input itself, so this scan also
    # catches UTF-16 files that a byte-substring check would miss; it runs before ET sees the file.
    with open(path, "rb") as fh:
        raw = fh.read()
    scan = expat.ParserCreate()  # nosemgrep: use-defused-xml
    scan.StartDoctypeDeclHandler = _reject_dtd
    scan.EntityDeclHandler = _reject_dtd
    scan.Parse(raw, True)
    return ET.parse(path)  # nosemgrep: use-defused-xml


def force_draft(path: str) -> None:
    tree = _parse(path)
    root = tree.getroot()
    ns = root.tag[1:root.tag.index("}")] if root.tag.startswith("{") else ""
    if ns:
        ET.register_namespace("", ns)
    tag = "{%s}status" % ns if ns else "status"
    # <status> directly under <Flow>; nested elements may also be named status.
    status = root.find(tag)
    if status is None:
        status = ET.SubElement(root, tag)
    status.text = "Draft"
    tree.write(path, encoding="UTF-8", xml_declaration=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: force_draft_status.py <flow-file>")
    force_draft(sys.argv[1])
