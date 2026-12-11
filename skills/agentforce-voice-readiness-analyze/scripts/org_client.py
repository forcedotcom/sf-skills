#!/usr/bin/env python3
"""Read-only Salesforce CLI helpers for the org-based audit.

Everything here reads: SOQL queries, `sf org list metadata`, and `sf project retrieve start` into a fresh
scratch project. Nothing is deployed, updated, activated or deleted, and no credential is read or printed:
authentication stays inside the `sf` CLI (log in with `sf org login web --alias NAME`).

All values interpolated into SOQL come from earlier query results and are checked against a strict pattern first.
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import strip_c_comments  # noqa: E402

ID_RE = re.compile(r"^[A-Za-z0-9]{15,18}$")
NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


class SfError(Exception):
    pass


def _env():
    env = dict(os.environ)
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    return env


def sf_json(args, cwd=None, timeout=900, allow_fail=False):
    env = _env()
    exe = shutil.which("sf", path=env["PATH"])
    if not exe:
        raise SfError("Salesforce CLI (sf) not found. Install it, then run: sf org login web --alias <name>")
    p = subprocess.run([exe] + list(args) + ["--json"], capture_output=True, text=True, cwd=cwd, env=env,
                       timeout=timeout)
    try:
        d = json.loads(p.stdout)
    except ValueError:
        raise SfError((p.stderr or p.stdout or "no output from sf")[:400])
    if d.get("status") != 0 and not allow_fail:
        raise SfError((d.get("message") or json.dumps(d))[:400])
    return d


def query(org, soql, tooling=False):
    args = ["data", "query", "-o", org, "-q", soql]
    if tooling:
        args.append("--use-tooling-api")
    return sf_json(args, timeout=300)["result"]["records"]


def clean(rec):
    rec = dict(rec)
    rec.pop("attributes", None)
    return rec


def in_list(values, pattern=ID_RE):
    vals = [v for v in values if v and pattern.match(v)]
    return "(" + ",".join("'%s'" % v for v in vals) + ")" if vals else "('')"


def chunks(seq, n):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


# ---------------------------------------------------------------- org + agent resolution
def resolve_org(ident):
    """Match an alias, username or instance URL against the orgs the CLI already knows. Returns (target, info)."""
    d = sf_json(["org", "list"], timeout=120)["result"]
    orgs, seen = [], set()
    for key, lst in d.items():
        if isinstance(lst, list):
            for o in lst:
                u = o.get("username")
                if u and u not in seen:
                    seen.add(u)
                    orgs.append(o)
    want = ident.strip().lower().rstrip("/")
    hit = [o for o in orgs if want in ((o.get("alias") or "").lower(), (o.get("username") or "").lower(),
                                        (o.get("instanceUrl") or "").lower().rstrip("/"))]
    if not hit:
        hit = [o for o in orgs if want and want in (o.get("instanceUrl") or "").lower()]
    if not hit:
        known = ", ".join(sorted({o.get("alias") or o.get("username") for o in orgs})) or "none"
        raise SfError(f"no authenticated org matches '{ident}'. Known to the CLI: {known}. To add one run: "
                      f"sf org login web --alias <name> [--instance-url <url>]  (log in in the browser; do not "
                      f"share credentials)")
    if len(hit) > 1:
        raise SfError(f"'{ident}' matches several orgs: {[o.get('alias') or o.get('username') for o in hit]}")
    o = hit[0]
    if o.get("connectedStatus") not in (None, "Connected"):
        raise SfError(f"org '{ident}' is {o.get('connectedStatus')}: run sf org login web --alias "
                      f"{o.get('alias') or ident}")
    return (o.get("alias") or o["username"]), o


def org_api_version(org):
    try:
        return sf_json(["org", "display", "-o", org], timeout=120)["result"].get("apiVersion") or "66.0"
    except SfError:
        return "66.0"


def list_bots(org):
    rows = query(org, "SELECT Id, DeveloperName, MasterLabel, BotUserId, AgentType, Type FROM BotDefinition "
                      "ORDER BY MasterLabel")
    return [clean(r) for r in rows]


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def pick_bot(bots, name):
    """Return (bot, candidates). bot is None when the name is ambiguous or unknown."""
    n = _norm(name)
    exact = [b for b in bots if b["Id"].lower() == name.lower() or n in (_norm(b["DeveloperName"]),
                                                                          _norm(b["MasterLabel"]))]
    if len(exact) == 1:
        return exact[0], exact
    if len(exact) > 1:
        return None, exact
    part = [b for b in bots if n and (n in _norm(b["DeveloperName"]) or n in _norm(b["MasterLabel"]))]
    if len(part) == 1:
        return part[0], part
    return None, part


def bot_versions(org, bot_id):
    rows = query(org, "SELECT Id, DeveloperName, VersionNumber, Status FROM BotVersion WHERE BotDefinitionId = "
                      f"'{bot_id}' ORDER BY VersionNumber DESC")
    return [clean(r) for r in rows]


def list_bundles(org, dev_name):
    d = sf_json(["org", "list", "metadata", "-o", org, "-m", "AiAuthoringBundle"], timeout=300)
    pat = re.compile(r"^%s_(\d+)$" % re.escape(dev_name))
    out = {}
    for r in d.get("result") or []:
        m = pat.match(r["fullName"])
        if m:
            out[int(m.group(1))] = r
    return out


def plan_version(versions, bundles, want_version=None, latest=False):
    """Decide which bundle to audit. Returns (bundle_number, why, notes)."""
    notes = []
    active = next((v for v in versions if v["Status"] == "Active"), None)
    newest = max(bundles) if bundles else None
    if want_version is not None:
        if want_version not in bundles:
            raise SfError(f"no authoring bundle numbered {want_version}. Available: {sorted(bundles)[-8:]}")
        return want_version, f"requested version {want_version}", notes
    if latest:
        return newest, "newest bundle (may be a draft)", notes
    if active and active["VersionNumber"] in bundles:
        if newest and newest > active["VersionNumber"]:
            notes.append(f"a newer bundle (_{newest}) exists, probably a draft: not audited. Use --latest to audit it")
        return active["VersionNumber"], f"Active version v{active['VersionNumber']}", notes
    if newest:
        notes.append("no Active BotVersion matched a bundle; auditing the newest bundle")
        return newest, "newest bundle (no Active version matched)", notes
    raise SfError("this agent has no AiAuthoringBundle, so it is not an Agent Script agent. Its planner is not "
                  "retrievable with the CLI. Export its instructions to a file and run audit.py --prompt FILE")


# ---------------------------------------------------------------- retrieval
def make_project(path, api):
    os.makedirs(path, exist_ok=False)
    with open(os.path.join(path, "sfdx-project.json"), "w") as f:
        json.dump({"packageDirectories": [{"path": "force-app", "default": True}], "namespace": "",
                   "sourceApiVersion": api}, f)
    os.makedirs(os.path.join(path, "force-app"), exist_ok=True)


def retrieve(org, proj, members):
    """Retrieve metadata members ('Type:Name') into proj. Never raises on partial failure: callers check files."""
    errs = []
    for batch in chunks(members, 40):
        args = ["project", "retrieve", "start", "-o", org]
        for m in batch:
            args += ["-m", m]
        d = sf_json(args, cwd=proj, timeout=1800, allow_fail=True)
        if d.get("status") != 0:
            errs.append((d.get("message") or json.dumps(d))[:300])
    return errs


def find_files(proj, suffix):
    out = {}
    for d, _, fns in os.walk(proj):
        for f in fns:
            if f.endswith(suffix):
                out[f[:-len(suffix)]] = os.path.join(d, f)
    return out


def apex_universe(org):
    """Every unmanaged Apex class in the org: {name: id}."""
    rows = query(org, "SELECT Id, Name FROM ApexClass WHERE NamespacePrefix = null")
    return {r["Name"]: r["Id"] for r in rows}


def class_closure(org, proj, seeds, universe, max_hops=3, cap=500, log=print):
    """Retrieve the bound classes and the helpers they name (like audit.bound_closure, but pulling from the org)."""
    have, missing, frontier = {}, [], sorted(seeds)
    for hop in range(max_hops + 1):
        need = [n for n in frontier if n not in have and NAME_RE.match(n)]
        if not need:
            break
        if len(have) + len(need) > cap:
            log(f"  closure capped at {cap} classes; {len(need)} not retrieved at hop {hop}")
            need = need[:max(0, cap - len(have))]
        retrieve(org, proj, [f"ApexClass:{n}" for n in need])
        files = find_files(proj, ".cls")
        nxt = set()
        for n in need:
            p = files.get(n)
            if not p:
                missing.append(n)
                continue
            have[n] = p
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = strip_c_comments(fh.read())
            text = re.sub(r"'(?:[^'\\\n]|\\.)*'", "''", text)
            for tok in set(re.findall(r"\b[A-Za-z_]\w*\b", text)):
                if tok in universe and tok not in have and tok != n and not tok.lower().endswith("test"):
                    nxt.add(tok)
        frontier = sorted(nxt)
    return have, missing


def test_classes(org, proj, bound_names, universe, have, cap=250, log=print):
    """Tests are found by name: contains 'test' and shares the first underscore segment of a bound class."""
    prefixes = {n.split("_")[0] for n in bound_names}
    cand = sorted(n for n in universe if "test" in n.lower() and n not in have and NAME_RE.match(n)
                  and any(n.startswith(p) for p in prefixes))
    if len(cand) > cap:
        log(f"  {len(cand)} candidate test classes; retrieving the first {cap}")
        cand = cand[:cap]
    if cand:
        retrieve(org, proj, [f"ApexClass:{n}" for n in cand])
    return cand
