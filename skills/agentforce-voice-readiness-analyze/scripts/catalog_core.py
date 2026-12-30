"""Registry for voice-readiness checks.

Every scanner emits findings that reference a check id. The report and the checklist doc are generated
from this registry, so they cannot drift apart from the scanners.

kind:
  auto    a scanner detects it from source
  review  needs judgment: scanners may surface candidates, Claude must read and decide
  live    needs org / call evidence (SOQL, debug logs, a real call)
scope (which voice agents it applies to):
  any     platform-neutral (prompt, tool code, config of any voice agent)
  sf      Agentforce / Salesforce (Agent Script, Apex, Flow, permission sets)
"""

SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
SEV_RANK = {s: i for i, s in enumerate(SEVERITIES)}

CATEGORIES = {
    "ENT": "Entity matching (ASR-proof lookups)",
    "TTS": "Spoken output (TTS-safe text)",
    "TURN": "Turn-taking and flow control",
    "DATA": "Data capture and integrity",
    "SAFE": "Safety, escalation and trust",
    "APEX": "Apex actions (Salesforce)",
    "FLOW": "Flow actions (Salesforce)",
    "PERM": "Permissions, sharing and deploy",
    "LAT": "Latency and dead air",
    "TEST": "Test standard",
    "OPS": "Observability, metrics and trade-offs",
}

C = {}


def add(cid, sev, kind, title, why, fix, accept="", tradeoff="", src="", scope="any"):
    assert cid not in C, f"duplicate check id {cid}"
    assert sev in SEV_RANK, (cid, sev)
    assert kind in ("auto", "review", "live"), (cid, kind)
    C[cid] = dict(id=cid, cat=cid.split("-")[0], sev=sev, kind=kind, title=title, why=why, fix=fix,
                  accept=accept, tradeoff=tradeoff, src=src, scope=scope)
