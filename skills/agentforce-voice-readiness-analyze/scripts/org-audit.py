#!/usr/bin/env python3
"""Audit a voice agent straight from a Salesforce org. Input: the org and the agent's name.

Usage:
  python3 -I org-audit.py --org ALIAS|USERNAME|URL --list
  python3 -I org-audit.py --org ALIAS --agent "Agent name or API name" [--version N | --latest]
                          [--out DIR] [--work DIR] [--no-live]

What it does (read-only; nothing is deployed, edited, activated or deleted):
  1. matches --org against the orgs the CLI is already logged in to (never asks for credentials)
  2. finds the agent by API name or label; lists candidates and stops if the name is ambiguous
  3. audits the Active version (or --version N / --latest) of its AiAuthoringBundle
  4. retrieves every Apex class and Flow the agent binds, the helpers they call and their test classes
  5. queries the org for what source cannot show: the bot user's permission sets and class/flow/VoiceCall grants,
     TraceFlag state, ApexLog volume, newer class versions
  6. runs the full audit on that snapshot and writes voice-readiness-report.md + findings.json

Not logged in? Run:  sf org login web --alias NAME   (sign in in the browser)
Exit code: 0 clean, 2 any CRITICAL, 3 org/agent could not be resolved, 4 agent has no Agent Script bundle.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit                                                    # noqa: E402
import org_client as oc                                         # noqa: E402
from org_live import live_checks                                # noqa: E402
from scan_agent import scan_agents                              # noqa: E402


def say(msg=""):
    print(msg, flush=True)


def show_bots(bots, title):
    say(title)
    for b in bots:
        say(f"  {b['DeveloperName']:<48} {b['MasterLabel']}  [{b.get('Type')}/{b.get('AgentType')}]")


def main(argv):
    ap = argparse.ArgumentParser(description="Voice-readiness audit from an org and an agent name.", add_help=True)
    ap.add_argument("--org", required=True, help="alias, username or instance URL of an org the CLI is logged in to")
    ap.add_argument("--agent", help="agent API name, label or Id")
    ap.add_argument("--list", action="store_true", help="list the agents in the org and exit")
    ap.add_argument("--version", type=int, help="audit this version number instead of the Active one")
    ap.add_argument("--latest", action="store_true", help="audit the newest bundle, even if it is an unsaved draft")
    ap.add_argument("--out", help="report directory (default ./voice-readiness-out/<agent>)")
    ap.add_argument("--work", help="where to put the retrieved snapshot (default /tmp/vrs-org/...; must not exist)")
    ap.add_argument("--no-live", action="store_true", help="skip the org queries (permissions, logging, versions)")
    a = ap.parse_args(argv)

    try:
        org, info = oc.resolve_org(a.org)
        label = info.get("alias") or info.get("username")
        say(f"Org: {label}  {info.get('instanceUrl')}")
        bots = oc.list_bots(org)
        if a.list or not a.agent:
            show_bots(bots, f"{len(bots)} agent(s) in {label}:")
            return 0 if a.list else 3
        bot, cands = oc.pick_bot(bots, a.agent)
        if not bot:
            if cands:
                show_bots(cands, f"'{a.agent}' matches {len(cands)} agents. Re-run with the exact API name or Id:")
            else:
                show_bots(bots, f"No agent matches '{a.agent}'. Agents in {label}:")
            return 3
        say(f"Agent: {bot['MasterLabel']}  (API name {bot['DeveloperName']}, {bot['Id']})")
        versions = oc.bot_versions(org, bot["Id"])
        bundles = oc.list_bundles(org, bot["DeveloperName"])
        try:
            n, why, notes = oc.plan_version(versions, bundles, a.version, a.latest)
        except oc.SfError as e:
            say(f"Cannot audit: {e}")
            return 4
        say(f"Version: {why} -> bundle {bot['DeveloperName']}_{n}")
        for x in notes:
            say(f"  note: {x}")

        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{label}-{bot['DeveloperName']}-{ts}")
        work = os.path.abspath(a.work or os.path.join("/tmp/vrs-org", safe))
        out = os.path.abspath(a.out or os.path.join("voice-readiness-out", bot["DeveloperName"]))
        os.makedirs(os.path.dirname(work), exist_ok=True)
        oc.make_project(work, oc.org_api_version(org))
        say(f"Snapshot: {work}")

        say("Retrieving the agent bundle ...")
        errs = oc.retrieve(org, work, [f"AiAuthoringBundle:{bot['DeveloperName']}_{n}"])
        agents = oc.find_files(work, ".agent")
        if not agents:
            say("Retrieve returned no .agent file. " + ("; ".join(errs) or ""))
            return 4
        agent_path = next(iter(agents.values()))
        _, facts = scan_agents(agent_path, work)
        bindings = [b for ft in facts for b in ft["bindings"]]
        apex_b = sorted({b["name"] for b in bindings if b["scheme"] == "apex"})
        flow_b = sorted({b["name"] for b in bindings if b["scheme"] == "flow"})
        say(f"Agent binds {len(apex_b)} Apex class(es) and {len(flow_b)} flow(s).")

        universe = oc.apex_universe(org)
        if apex_b:
            say("Retrieving bound Apex classes and the helpers they call ...")
            have, missing = oc.class_closure(org, work, [c for c in apex_b if c in universe], universe, log=say)
            say(f"  {len(have)} class(es) retrieved" + (f"; not found in the org: {missing[:6]}" if missing else ""))
            tests = oc.test_classes(org, work, list(have), universe, have, log=say)
            say(f"  {len(tests)} candidate test class(es) retrieved")
        if flow_b:
            say("Retrieving bound flows ...")
            flow_errs = oc.retrieve(org, work, [f"Flow:{f}" for f in flow_b if oc.NAME_RE.match(f)])
            got = oc.find_files(work, ".flow-meta.xml")
            lost = [f for f in flow_b if f not in got]
            say(f"  {len(flow_b) - len(lost)} of {len(flow_b)} flow(s) retrieved"
                + (f"; NOT retrieved, so not audited: {lost[:6]}" if lost else ""))
            if flow_errs:
                say("  flow retrieve reported: " + " | ".join(flow_errs)[:600])

        os.makedirs(out, exist_ok=True)
        live_args = []
        if not a.no_live:
            say("Reading live org state (permissions, logging, versions) ...")
            live = live_checks(org, label, bot, versions, n, bundles, bindings, universe, log=say)
            with open(agent_path, "rb") as fh:
                digest = hashlib.md5(fh.read()).hexdigest()
            live["facts"].insert(4, dict(area="Agent", item="Bundle md5 (as retrieved)", value=digest, status="info"))
            live["source"] = f"{label} / {bot['DeveloperName']} v{n}"
            live["read_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            lp = os.path.join(out, "live-org-facts.json")
            with open(lp, "w") as f:
                json.dump(live, f, indent=2)
            live_args = ["--live", lp]
        say("Running the audit ...")
        say()
        # --expect-bound: the bound classes and flows were requested above, so one with no retrieved source must
        # surface as a finding rather than leave the report looking clean.
        return audit.main([work, "--out", out, "--name", f"{bot['MasterLabel']} (v{n})", "--expect-bound"]
                          + live_args)
    except oc.SfError as e:
        say(f"error: {e}")
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
