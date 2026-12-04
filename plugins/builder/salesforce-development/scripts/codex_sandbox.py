#!/usr/bin/env python3
"""Codex sandbox help for the Salesforce CLI: failure detection, readiness row, profile setup.

Codex's default sandbox blocks writes outside the workspace and turns the network off,
so an agent-run `sf` command fails with EPERM on ~/.sf and cannot reach the org. A plugin
cannot declare permissions in the Codex manifest, so the fix is user config. This module
is stdlib-only, local-only (no network) and fails open.
"""
import difflib
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile
import time

try:
    import tomllib
except ImportError:  # Python < 3.11: skip TOML validation
    tomllib = None

try:
    from sf_shim import literal_sf_commands as sf_commands
except Exception:  # fail open: no note without the shim
    def sf_commands(command):
        return []

PROFILE = "salesforce-dev"
README_SECTION = "Codex sandbox and launch requirements"
ROW_TEXT = ("sandbox: Codex may block `sf` writes to ~/.sf and network access. "
            "See the plugin README section \"" + README_SECTION + "\", or ask to "
            "run the Codex sandbox setup.")

_MAX_SCAN = 20000
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
_FS_DENIED = re.compile(
    r"(?:EPERM|EACCES|Operation not permitted|Permission denied|access was denied)"
    r"[^\n]*[/\\]\.(?:sf|sfdx)\b", re.IGNORECASE)
_NET_DENIED = re.compile(
    r"ENOTFOUND|EAI_AGAIN|getaddrinfo", re.IGNORECASE)


def codex_home(env=None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("CODEX_HOME") or (Path.home() / ".codex"))


def config_path(env=None) -> Path:
    return codex_home(env) / "config.toml"


def render_profile(home=None) -> str:
    """The copy-paste permissions profile. Codex accepts `~/` keys, so no home path is needed."""
    return (
        '[permissions.%s]\nextends = ":workspace"\n\n'
        '[permissions.%s.network]\nenabled = true\n\n'
        '[permissions.%s.filesystem]\n"~/.sf" = "write"\n"~/.sfdx" = "write"\n'
        % (PROFILE, PROFILE, PROFILE))


def _is_sf_call(command, depth=0) -> bool:
    """True when the command runs sf/sfdx in command position, also inside `bash -lc "..."`."""
    if not isinstance(command, str):
        return False
    if sf_commands(command):
        return True
    if depth >= 2:
        return False
    try:
        tokens = shlex.split(command)
    except ValueError:
        return False
    for index, token in enumerate(tokens):
        if os.path.basename(token) in _SHELLS:
            for offset, flag in enumerate(tokens[index + 1:index + 4], index + 1):
                if re.fullmatch(r"-[a-z]*c[a-z]*", flag) and offset + 1 < len(tokens):
                    return _is_sf_call(tokens[offset + 1], depth + 1)
            break
    return False


def _flatten(response) -> str:
    if isinstance(response, str):
        return response[-_MAX_SCAN:]
    if isinstance(response, dict):
        parts = [response.get(k) for k in ("stderr", "stdout", "output", "error")]
        return "\n".join(p for p in parts if isinstance(p, str))[-_MAX_SCAN:]
    return ""


def failure_kind(command, response, env=None):
    """'filesystem', 'network' or None for one finished shell call.

    Codex sets CODEX_SANDBOX* only on the sandboxed shell child, never in the hook's own
    environment, so there is no env gate: only Codex loads the Codex hook file. The
    network note also requires that the Codex config does not enable network.
    """
    env = os.environ if env is None else env
    try:
        if not _is_sf_call(command):
            return None
        if isinstance(response, dict):
            for key in ("exit_code", "exitCode", "returncode"):
                code = response.get(key)
                if isinstance(code, int) and not isinstance(code, bool) and code == 0:
                    return None
        text = _flatten(response)
        if not text:
            return None
        if _FS_DENIED.search(text):
            return "filesystem"
        if _NET_DENIED.search(text) and not _network_enabled(_read_config(env)):
            return "network"
    except Exception:
        return None
    return None


def failure_note(command, response, entry="sf-context", env=None):
    """Model-visible guidance for a sandbox-blocked `sf` call, or ''."""
    kind = failure_kind(command, response, env)
    if not kind:
        return ""
    what = ("writes to ~/.sf or ~/.sfdx (EPERM)" if kind == "filesystem"
            else "network access")
    return (
        "Salesforce Development: this `sf` command failed, most likely because the Codex sandbox blocks "
        + what + ". This is most likely not a CLI install, plugin, or org problem. "
        "Do not report the CLI as missing and do not silently fall back to another route "
        "such as the Headless 360 MCP. Tell the user: Codex's default sandbox blocks "
        "writes outside the workspace and turns the network off; the persistent fix is a "
        "Codex permissions profile that makes ~/.sf and ~/.sfdx writable and enables "
        "network (see the plugin README section \"" + README_SECTION + "\"). Offer to run "
        + entry + " codex-sandbox plan to show the exact change to ~/.codex/config.toml. "
        "For a one-off, rerun this command with sandbox_permissions=\"require_escalated\"; "
        "Codex handles that request under your approval settings, which usually means a user prompt.")


def _read_config(env) -> str:
    try:
        return config_path(env).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ""


def _strip_comments(text: str) -> str:
    return re.sub(r"(?m)^\s*#.*$", "", text)


def _network_enabled(text: str) -> bool:
    text = _strip_comments(text)
    return bool(re.search(r"danger-full-access", text)
                or re.search(r"\[permissions\.[^\]]*network\]\s*(?:#[^\n]*\n\s*)*enabled\s*=\s*true",
                             text)
                or re.search(r"network_access\s*=\s*true", text))


def _configured(text: str) -> bool:
    text = _strip_comments(text)
    if re.search(r"danger-full-access", text):
        return True
    fs = re.search(r"\.sf[\"']?\s*=\s*[\"']write", text) or re.search(
        r"writable_roots[^\]]*\.sf", text, re.DOTALL)
    return bool(fs and _network_enabled(text))


def _live_unwritable(env) -> bool:
    """Inside a Codex shell sandbox: can a file be created under ~/.sf? True means no."""
    if not env.get("CODEX_SANDBOX"):
        return False
    target = Path.home() / ".sf"
    if not target.is_dir():
        return False
    name = None
    try:
        handle, name = tempfile.mkstemp(prefix=".sf-writable-", dir=str(target))
        os.close(handle)
    except OSError:
        return True
    finally:
        if name:
            try:
                os.unlink(name)
            except OSError:
                pass
    return False


def readiness_row(env=None):
    """One status row when sandbox config for `sf` looks missing, else ''. Local only.

    Hooks run outside the shell sandbox, so a write test there proves nothing; the live
    test applies only when this process is itself sandboxed. Otherwise read the Codex
    config as a heuristic.
    """
    env = os.environ if env is None else env
    try:
        if _live_unwritable(env):
            return ROW_TEXT
        return "" if _configured(_read_config(env)) else ROW_TEXT
    except Exception:
        return ""


# --- opt-in profile setup ---------------------------------------------------------

_Q = r"[\"']?"
_LINE = lambda key: re.compile(r"^\s*%s%s%s\s*=" % (_Q, key, _Q), re.MULTILINE)
_SEG = r"(?:\"[^\"\n]*\"|'[^'\n]*'|[A-Za-z0-9_\-]+)"
_HEADER_INNER = r"%s(?:\s*\.\s*%s)*" % (_SEG, _SEG)
_HEADER_SHAPE = r"^\s*\[\[?\s*(%s)\s*\]\]?\s*(?:#.*)?$"
_HDR_RE = re.compile(_HEADER_SHAPE % _HEADER_INNER)
_KEY_RE = re.compile(r"^\s*([^=\n\[#]+?)\s*=")


def _norm_key(key):
    return re.sub(r"[\s\"']", "", key)


def _has_profile(text):
    """True when `permissions.<PROFILE>` is defined in any TOML form: table header,
    dotted/quoted header, or a key joined to the current table (`[permissions]` +
    `salesforce-dev.extends = ...`)."""
    target = "permissions." + PROFILE
    table = ""
    for line in text.split("\n"):
        header = _HDR_RE.match(line)
        if header:
            table = _norm_key(header.group(1))
            full = table
        else:
            key = _KEY_RE.match(line)
            if not key:
                continue
            full = _norm_key(key.group(1))
            if table:
                full = table + "." + full
        if full == target or full.startswith(target + "."):
            return True
    return False


_SWW_RE = re.compile(r"^\s*\[\s*[\"']?sandbox_workspace_write[\"']?\s*[\].]", re.MULTILINE)
_TABLE_RE = re.compile(_HEADER_SHAPE % _HEADER_INNER, re.MULTILINE)


def _top_level_key(text, key):
    """Match of `key =` or `key.x =` among top-level lines (before the first [table] header)."""
    header = _TABLE_RE.search(text)
    end = header.start() if header else len(text)
    return re.compile(r"^\s*%s%s%s\s*[=.]" % (_Q, re.escape(key), _Q), re.MULTILINE).search(text, 0, end)


def _unverifiable_without_tomllib(text):
    """Multi-line strings or arrays defeat the line-based checks, so refuse without a parser."""
    if '"""' in text or "'''" in text:
        return True
    for line in text.split("\n"):
        if re.search(r"=\s*\[", line) and line.count("[") != line.count("]"):
            return True
    return False


def plan(text, home=None):
    """Pure planner. Returns {status, reason, new_text}; status create|update|already|refuse."""
    text = text or ""
    if tomllib is None and _unverifiable_without_tomllib(text):
        return {"status": "refuse", "reason": "cannot confirm the change is valid TOML on "
                "Python < 3.11; use the manual steps", "new_text": text}
    profile = render_profile()
    has_default = _LINE("default_permissions").search(text)
    has_table = _has_profile(text)
    if has_default and has_table:
        if re.search(r"^\s*%sdefault_permissions%s\s*=\s*[\"']%s[\"']" % (_Q, _Q, re.escape(PROFILE)),
                     text, re.MULTILINE):
            return {"status": "already", "reason": "The %s profile is already the default." % PROFILE,
                    "new_text": text}
        return {"status": "refuse", "reason": "A different default_permissions is already set.",
                "new_text": text}
    if has_default:
        return {"status": "refuse", "reason": "default_permissions is already set to another profile.",
                "new_text": text}
    mode = _LINE("sandbox_mode").search(text)
    if mode:
        line_no = text.count("\n", 0, mode.start()) + 1
        return {"status": "refuse", "reason": "sandbox_mode is set on line %d (top level or under a "
                "[profiles.*] table); Codex ignores sandbox_mode once default_permissions is set." % line_no,
                "new_text": text}
    sww = _SWW_RE.search(text) or _top_level_key(text, "sandbox_workspace_write")
    if sww:
        line_no = text.count("\n", 0, sww.start()) + 1
        return {"status": "refuse", "reason": "sandbox_workspace_write is set on line %d; Codex ignores it "
                "once a named permissions profile is the default, so your existing writable_roots / "
                "network_access would silently stop applying." % line_no, "new_text": text}
    perm = _top_level_key(text, "permissions")
    if perm:
        line_no = text.count("\n", 0, perm.start()) + 1
        return {"status": "refuse", "reason": "A top-level permissions key is set on line %d (inline table "
                "or dotted key); adding [permissions.%s] would make the config invalid TOML."
                % (line_no, PROFILE), "new_text": text}
    if has_table:
        return {"status": "refuse", "reason": "A %s permissions profile already exists without being the default." % PROFILE,
                "new_text": text}
    body = text
    sep = "" if not body or body.endswith("\n\n") else ("\n" if body.endswith("\n") else "\n\n")
    new = 'default_permissions = "%s"\n\n' % PROFILE + body + sep + ("\n" if body else "") + profile
    if tomllib is not None:
        try:
            tomllib.loads(text)
        except Exception as exc:
            return {"status": "refuse", "reason": "existing config.toml is not valid TOML: %s" % exc,
                    "new_text": text}
        try:
            tomllib.loads(new)
        except Exception as exc:
            return {"status": "refuse", "reason": "generated config would not be valid TOML: %s" % exc,
                    "new_text": text}
    return {"status": "update" if body else "create", "reason": "", "new_text": new}


def _diff(old, new, path) -> str:
    return "".join(difflib.unified_diff(
        old.splitlines(True), new.splitlines(True), "a/" + path.name, "b/" + path.name))


def _manual() -> str:
    return ("Manual setup: remove sandbox_mode / [sandbox_workspace_write] / any other "
            "default_permissions, then add to ~/.codex/config.toml (Codex accepts `~/` paths):\n"
            'default_permissions = "%s"   # must come before any [table]\n\n%s'
            % (PROFILE, render_profile()))


def run(argv, env=None, out=None) -> int:
    """`codex-sandbox [plan|apply --yes]`. plan never writes. apply needs --yes."""
    out = out or sys.stdout
    env = os.environ if env is None else env
    mode = argv[0] if argv else "plan"
    if mode not in ("plan", "apply"):
        print("Usage: sf-context codex-sandbox [plan|apply --yes]", file=sys.stderr)
        return 1
    home_env = env.get("CODEX_HOME")
    if home_env and not Path(home_env).is_dir():
        print("CODEX_HOME points to %s, which does not exist; Codex will not start with it\n%s"
              % (home_env, _manual()), file=out)
        return 2
    path = config_path(env)
    if path.is_symlink():
        path = Path(os.path.realpath(str(path)))
    try:
        data = path.read_bytes() if path.exists() else b""
        has_bom = data.startswith(b"\xef\xbb\xbf")
        raw = data.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        print("Cannot read %s: %s" % (path, exc), file=out)
        return 2
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n") if crlf else raw
    result = plan(text)
    if result["status"] == "already":
        print(result["reason"] + " No change.", file=out)
        return 0
    if result["status"] == "refuse":
        print("Not changing %s: %s\n%s" % (path, result["reason"], _manual()), file=out)
        return 2
    print("Proposed change to %s:\n%s" % (path, _diff(text, result["new_text"], path)), file=out)
    if crlf and raw.count("\r\n") != raw.count("\n"):
        print("Note: the file has mixed line endings; all of them will become CRLF.", file=out)
    if has_bom:
        print("Note: the UTF-8 BOM at the start of the file will be removed.", file=out)
    if mode == "plan" or "--yes" not in argv[1:]:
        print("No change made. After the user agrees, rerun with: codex-sandbox apply --yes "
              "(writing ~/.codex needs sandbox_permissions=\"require_escalated\"). "
              "Restart Codex to pick up the profile.", file=out)
        return 0
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        mode_bits = path.stat().st_mode & 0o7777 if path.exists() else None
        if path.exists():
            backup = path.with_name(path.name + ".bak-" + time.strftime("%Y%m%d%H%M%S"))
            shutil.copy2(str(path), str(backup))
            print("Backed up to %s" % backup, file=out)
        handle, tmp = tempfile.mkstemp(prefix=".config-", dir=str(path.parent))
        new_text = result["new_text"].replace("\n", "\r\n") if crlf else result["new_text"]
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_text)
        if mode_bits is not None:
            os.chmod(tmp, mode_bits)
        os.replace(tmp, str(path))
    except OSError as exc:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        print("Could not write %s: %s. Rerun with escalation, or use the manual steps.\n%s"
              % (path, exc, _manual()), file=out)
        return 2
    print("Wrote the %s profile. Restart Codex to apply it." % PROFILE, file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
