#!/usr/bin/env python3
"""Live org checks for the org-based audit. Read-only SOQL only.

Source files cannot say what the bot user is allowed to do, whether logging is on, or which agent version is
Active. These queries can. The principle: when a query fails, say so in the facts and raise NO finding from
it. A missing answer is never reported as a missing grant.

Returns a dict:
  facts        rows for the report's "Live org facts" table: {area, item, value, status(ok|warn|fail|info)}
  findings     finding() dicts for confirmed problems
  checked      check ids this module actually evaluated against the org
  annotations  {check id: sentence} appended to scanner findings (e.g. APEX-02/03 confirmed or relaxed)
  vc_read      True / False / None: does the bot user hold Read on VoiceCall
"""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import finding  # noqa: E402
from org_client import ID_RE, NAME_RE, SfError, chunks, clean, in_list, query  # noqa: E402

VER = re.compile(r"^(.*)_V(\d+)$")
NS = re.compile(r"^([A-Za-z][A-Za-z0-9]*)__(\w+)$")      # Ns__Name: a managed-package class or flow
LOG_CAP = 1000 * 1024 * 1024


def _parse_dt(s):
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z")
    except (TypeError, ValueError):
        return None


def live_checks(org, org_label, bot, versions, audited_version, bundles, bindings, universe, log=print):
    L = dict(facts=[], findings=[], checked=[], annotations={}, vc_read=None)
    here = f"(org: {org_label})"
    now = datetime.datetime.now(datetime.timezone.utc)

    def fact(area, item, value, status="info"):
        L["facts"].append(dict(area=area, item=item, value=str(value), status=status))

    def add(check, ev, sev=None, note=None):
        L["findings"].append(finding(check, here, 1, ev, sev=sev, note=note))

    # ---- agent + versions
    act = next((v for v in versions if v["Status"] == "Active"), None)
    fact("Agent", "Target", f"{bot['MasterLabel']} ({bot['DeveloperName']}, {bot['Id']})")
    fact("Agent", "Type", f"{bot.get('Type')} / {bot.get('AgentType')}")
    fact("Agent", "Active version", f"v{act['VersionNumber']}" if act else "none", "ok" if act else "warn")
    fact("Agent", "Audited bundle", f"{bot['DeveloperName']}_{audited_version}")
    newer = [n for n in bundles if n > (act["VersionNumber"] if act else 0)]
    if newer:
        fact("Agent", "Newer bundles (drafts)", ", ".join(f"_{n}" for n in sorted(newer)[-5:]) +
             " (not audited unless --latest)")

    # ---- bot user
    uid = bot.get("BotUserId")
    if not uid or not ID_RE.match(uid):
        add("PERM-05", f"{bot['DeveloperName']} has no running user (BotUserId is empty)")
        fact("Bot user", "Running user", "none", "fail")
        return L
    try:
        u = [clean(r) for r in query(org, "SELECT Id, Username, Name, IsActive, Profile.Name FROM User WHERE Id = "
                                          f"'{uid}'")]
        if u:
            prof = (u[0].get("Profile") or {}).get("Name")
            fact("Bot user", "Running user", f"{u[0]['Name']} ({u[0]['Username']}), profile {prof}, "
                 f"{'active' if u[0]['IsActive'] else 'INACTIVE'}", "ok" if u[0]["IsActive"] else "fail")
    except SfError as e:
        fact("Bot user", "Running user", f"could not read: {e}", "warn")

    # ---- permission sets of the bot user (incl. permission set group components)
    set_ids, set_names = [], {}
    perm_ok = False
    run_flow = False
    try:
        rows = [clean(r) for r in query(
            org, "SELECT PermissionSetId, PermissionSet.Name, PermissionSet.Type, PermissionSet.IsOwnedByProfile, "
                 "PermissionSet.PermissionsRunFlow, PermissionSet.PermissionSetGroupId FROM "
                 f"PermissionSetAssignment WHERE AssigneeId = '{uid}'")]
        groups = []
        for r in rows:
            ps = r.get("PermissionSet") or {}
            set_ids.append(r["PermissionSetId"])
            set_names[r["PermissionSetId"]] = ps.get("Name") or r["PermissionSetId"]
            run_flow = run_flow or bool(ps.get("PermissionsRunFlow"))
            if ps.get("Type") == "Group" and ps.get("PermissionSetGroupId"):
                groups.append(ps["PermissionSetGroupId"])
        if groups:
            comp = [clean(r) for r in query(org, "SELECT PermissionSetId, PermissionSet.Name, "
                                                  "PermissionSet.PermissionsRunFlow FROM PermissionSetGroupComponent "
                                                  f"WHERE PermissionSetGroupId IN {in_list(groups)}")]
            for r in comp:
                if r["PermissionSetId"] not in set_names:
                    set_ids.append(r["PermissionSetId"])
                    ps = r.get("PermissionSet") or {}
                    set_names[r["PermissionSetId"]] = (ps.get("Name") or r["PermissionSetId"]) + " (via group)"
                    run_flow = run_flow or bool(ps.get("PermissionsRunFlow"))
        perm_ok = bool(set_ids)
        fact("Bot user", "Permission sets", f"{len(set_ids)}: " + ", ".join(sorted(set_names.values()))[:300],
             "ok" if perm_ok else "fail")
    except SfError as e:
        fact("Bot user", "Permission sets", f"could not read: {e}", "warn")

    # ---- Apex class grants for the bound classes (PERM-01) and stale grants (PERM-04)
    id2name = {v: k for k, v in universe.items()}
    all_apex = sorted({b["name"] for b in bindings if b["scheme"] == "apex"})
    managed_apex = [c for c in all_apex if NS.match(c)]
    bound_apex = [c for c in all_apex if not NS.match(c)]
    if managed_apex:
        fact("Permissions", "Managed-package Apex bound by the agent", f"{len(managed_apex)}: "
             f"{', '.join(managed_apex)[:200]} (grants and source not checked)", "info")
    if perm_ok:
        try:
            granted_ids = set()
            for part in chunks(set_ids, 150):
                for r in query(org, "SELECT SetupEntityId FROM SetupEntityAccess WHERE SetupEntityType = "
                                    f"'ApexClass' AND ParentId IN {in_list(part)}"):
                    granted_ids.add(r["SetupEntityId"])
            granted = {id2name[i] for i in granted_ids if i in id2name}
            L["checked"].append("PERM-01")
            miss = [c for c in bound_apex if c not in granted]
            fact("Permissions", "Bound Apex classes granted to the bot", f"{len(bound_apex) - len(miss)} of "
                 f"{len(bound_apex)}", "ok" if not miss else "fail")
            for c in miss:
                add("PERM-01", f"apex://{c} is bound by the agent but none of the bot user's {len(set_ids)} "
                               f"permission sets grants it (checked SetupEntityAccess in the org)",
                    note="confirmed against the org. Grant it in the permission set the bot holds, then re-query. "
                         "A new _Vn needs its own classAccess")
            roots = {}
            for c in bound_apex:
                m = VER.match(c)
                if m:
                    roots[m.group(1)] = max(roots.get(m.group(1), 0), int(m.group(2)))
            stale = sorted(c for c in granted for m in [VER.match(c)] if m and m.group(1) in roots
                           and int(m.group(2)) < roots[m.group(1)])
            if stale:
                L["checked"].append("PERM-04")
                add("PERM-04", f"{len(stale)} superseded class version(s) still granted to the bot: {stale[:8]}"
                               f"{' ...' if len(stale) > 8 else ''}",
                    note="remove only after the rebind is verified on a real call and a rollback version is named")
        except SfError as e:
            fact("Permissions", "Bound Apex class grants", f"could not read: {e}", "warn")

        # ---- flows
        bound_flows = sorted({b["name"] for b in bindings if b["scheme"] == "flow"})
        if bound_flows:
            try:
                bare = {}
                for fn in bound_flows:
                    m = NS.match(fn)
                    bare[fn] = (m.group(1), m.group(2)) if m else (None, fn)
                fl = [clean(r) for r in query(
                    org, "SELECT ApiName, NamespacePrefix, DurableId, ActiveVersionId, LatestVersionId, ProcessType "
                         f"FROM FlowDefinitionView WHERE ApiName IN {in_list([v[1] for v in bare.values()], NAME_RE)}")]
                have = {(r.get("NamespacePrefix") or None, r["ApiName"]): r for r in fl}
                by = {fn: have[k] for fn, k in bare.items() if k in have}
                L["checked"].append("FLOW-08")
                fgr = set()
                for part in chunks(set_ids, 150):
                    for r in query(org, "SELECT SetupEntityId FROM SetupEntityAccess WHERE SetupEntityType = "
                                        f"'FlowDefinition' AND ParentId IN {in_list(part)}"):
                        fgr.add(r["SetupEntityId"])
                for fn in bound_flows:
                    r = by.get(fn)
                    if not r:
                        add("FLOW-08", f"flow://{fn} is bound by the agent and does not exist in the org")
                        continue
                    if not r.get("ActiveVersionId"):
                        add("FLOW-08", f"flow://{fn} exists but has no active version", sev="HIGH",
                            note="confirmed against the org (FlowDefinitionView.ActiveVersionId is empty)")
                    if r["DurableId"] not in fgr and not run_flow and not NS.match(fn):
                        add("PERM-02", f"flow://{fn} is not granted to any of the bot user's permission sets and "
                                       f"none holds Run Flows", sev="MEDIUM",
                            note="confirmed against the org. Flows can still run under other access paths: prove "
                                 "it with one preview run before changing anything")
                L["checked"].append("PERM-02")
                fact("Flows", "Bound flows", f"{len(by)} of {len(bound_flows)} found, "
                     f"{sum(1 for r in by.values() if r.get('ActiveVersionId'))} active",
                     "ok" if len(by) == len(bound_flows) and all(r.get("ActiveVersionId") for r in by.values())
                     else "fail")
            except SfError as e:
                fact("Flows", "Bound flows", f"could not read: {e}", "warn")

        # ---- VoiceCall access (decides whether plain SOQL on VoiceCall works for the bot)
        try:
            rows = [clean(r) for r in query(
                org, "SELECT ParentId, PermissionsRead, PermissionsEdit FROM ObjectPermissions WHERE SobjectType = "
                     f"'VoiceCall' AND ParentId IN {in_list(set_ids)}")]
            readers = sorted({set_names.get(r["ParentId"], r["ParentId"]) for r in rows if r.get("PermissionsRead")})
            editors = sorted({set_names.get(r["ParentId"], r["ParentId"]) for r in rows if r.get("PermissionsEdit")})
            L["vc_read"] = bool(readers)
            fact("Permissions", "VoiceCall Read for the bot (object level; field level and sharing not read)",
                 ", ".join(readers) if readers else "NONE (fine only if every VoiceCall query in bound Apex uses "
                                                    "SYSTEM_MODE)", "ok" if readers else "warn")
            fact("Permissions", "VoiceCall Edit for the bot (object level)",
                 ", ".join(editors) if editors else "NONE (fine only if VoiceCall DML in bound Apex uses "
                                                    "SYSTEM_MODE)", "ok" if editors else "warn")
            if readers:
                txt = (f"The bot's permission sets ({', '.join(readers)[:120]}) currently grant Read on VoiceCall, "
                       f"so this works today. It breaks silently if a deploy drops that grant (this has happened) "
                       f"and field-level access was not checked. Severity lowered one level.")
            else:
                txt = ("Confirmed against the org: none of the bot user's permission sets grants Read on VoiceCall, "
                       "so a plain query returns 0 rows for the bot even though admin tests pass.")
            L["annotations"]["APEX-02"] = txt
            L["annotations"]["APEX-03"] = txt
        except SfError as e:
            fact("Permissions", "VoiceCall access", f"could not read: {e}", "warn")

    # ---- TraceFlag
    try:
        tf = [clean(r) for r in query(org, "SELECT Id, StartDate, ExpirationDate, DebugLevel.DeveloperName FROM "
                                           f"TraceFlag WHERE TracedEntityId = '{uid}' ORDER BY ExpirationDate DESC "
                                           f"LIMIT 1", tooling=True)]
        L["checked"].append("PERM-06")
        if not tf:
            add("PERM-06", "no TraceFlag has ever been set on the bot user", sev="MEDIUM",
                note="the next failed call leaves no Apex log. Create a TraceFlag before testing")
            fact("Logging", "TraceFlag on the bot user", "none", "fail")
        else:
            exp = _parse_dt(tf[0].get("ExpirationDate"))
            lvl = (tf[0].get("DebugLevel") or {}).get("DeveloperName")
            if exp and exp < now:
                hrs = (now - exp).total_seconds() / 3600
                add("PERM-06", f"the bot user's latest TraceFlag {tf[0]['Id']} expired {hrs:.1f} h ago "
                               f"({tf[0]['ExpirationDate']})", sev="MEDIUM",
                    note="confirmed against the org: logging is off right now, so a failed call leaves no Apex log. "
                         "Max span is 24 h; renew before the next test or live call")
                fact("Logging", "TraceFlag on the bot user", f"EXPIRED {hrs:.1f} h ago (level {lvl})", "fail")
            elif exp:
                fact("Logging", "TraceFlag on the bot user",
                     f"active for another {(exp - now).total_seconds() / 3600:.1f} h (level {lvl})", "ok")
    except SfError as e:
        fact("Logging", "TraceFlag", f"could not read: {e}", "warn")

    # ---- ApexLog volume
    try:
        r = query(org, "SELECT SUM(LogLength) total, COUNT(Id) n FROM ApexLog", tooling=True)[0]
        tot, n = int(r.get("total") or 0), int(r.get("n") or 0)
        pct = 100.0 * tot / LOG_CAP
        L["checked"].append("TEST-07")
        fact("Logging", "ApexLog volume", f"{tot / 1048576:.0f} MB in {n} logs ({pct:.0f}% of the 1000 MB cap)",
             "warn" if pct >= 70 else "ok")
        if pct >= 70:
            add("TEST-07", f"ApexLog volume is {tot / 1048576:.0f} MB ({pct:.0f}% of the 1000 MB org cap)",
                note="logging stops silently at the cap. Delete reviewed logs (one Tooling DELETE per record)")
    except (SfError, ValueError, IndexError) as e:
        fact("Logging", "ApexLog volume", f"could not read: {e}", "warn")

    # ---- newer versions of a bound class exist in the org (APEX-09)
    newest = {}
    for name in universe:
        m = VER.match(name)
        if m:
            newest[m.group(1)] = max(newest.get(m.group(1), 0), int(m.group(2)))
    stale_b = []
    for c in bound_apex:
        m = VER.match(c)
        if m and newest.get(m.group(1), 0) > int(m.group(2)):
            stale_b.append((c, f"{m.group(1)}_V{newest[m.group(1)]}"))
    L["checked"].append("APEX-09")
    for c, nw in stale_b:
        add("APEX-09", f"the audited agent binds {c} but the org also has {nw}",
            note="confirm which version is intended. A newer unbound class may be the fix that was never rebound; "
                 "never edit a bound class in place, ship the _Vn and rebind in a new agent version")
    return L
