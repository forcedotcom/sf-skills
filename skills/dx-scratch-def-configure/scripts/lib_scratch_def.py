#!/usr/bin/env python3
"""Deterministic scratch-def validate / enrich / map helpers.

Optional draft-07 check against references/project-scratch-def.schema.json
when jsonschema is installed. Feature tokens come from the PUBLIC catalog
(live or project cache; shipped snapshot JSON last). Missing jsonschema is
not a hard fail: warn, ask the user to install, continue if install fails.

map/validate/preview/apply load the PUBLIC catalog into in-memory maps. A
calendar-day cache lives at ``{sfdx_root}/cache/public-config-values-YYYY-MM-DD.json``
(sibling of ``config/``) — never the skill package and never under ``config/``.
The shipped references/ snapshot is last-resort only when live fetch fails and
no prior project cache is usable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from copy import deepcopy
from datetime import date, timedelta
from difflib import get_close_matches
from pathlib import Path
from typing import Any

# Keep bytecode out of the skill package so a later factory sync cannot
# promote local __pycache__ into unified-sors reference_artifacts.
sys.dont_write_bytecode = True

try:
    from jsonschema import Draft7Validator
except ImportError:  # pragma: no cover — preview/apply still run; agent asks to install
    Draft7Validator = None  # type: ignore[misc, assignment]

JSONSCHEMA_MISSING_WARNING = (
    "jsonschema not installed; ask the user to install it with: "
    "python3 -m pip install jsonschema (or python -m pip install jsonschema). "
    "If install fails, continue without the draft-07 schema check — "
    "preview/apply still run."
)

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
REF_DIR = SKILL_DIR / "references"
SCHEMA_PATH = REF_DIR / "project-scratch-def.schema.json"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

def catalog_editions(features_doc: dict | None) -> set[str]:
    """Valid editions: the live docs list, else the shipped schema enum, else none.

    An empty set means "unknown" and skips the edition check rather than
    rejecting every value.
    """
    eds = (features_doc or {}).get("editions")
    if isinstance(eds, list) and eds:
        return {str(e) for e in eds}
    try:
        schema = load_snapshot_schema()
        enum = (
            (schema.get("definitions") or {}).get("edition", {}).get("enum")
            or (schema.get("properties") or {}).get("edition", {}).get("enum")
        )
    except (OSError, ValueError, AttributeError):
        enum = None
    return {str(e) for e in enum} if isinstance(enum, list) else set()


def _illegal_edition(edition: Any, editions: set[str]) -> str | None:
    if not editions or edition in editions:
        return None
    return f"illegal edition '{edition}' — must be one of {sorted(editions)}"


# Restricted My Domain tokens — whole tokens only, not substrings
# (so "Enforcement Demo" / "SalesforceDemo" are left intact).
RESTRICTED_ORGNAME = {
    "salesforce",
    "force",
    "cloudforce",
    "database",
}
_RESTRICTED_ORGNAME_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])("
    + "|".join(
        sorted((re.escape(w) for w in RESTRICTED_ORGNAME), key=len, reverse=True)
    )
    + r")(?![A-Za-z0-9])"
)


def load_cache() -> tuple[dict, dict]:
    features = json.loads((REF_DIR / "features.json").read_text(encoding="utf-8"))
    settings = json.loads((REF_DIR / "settings-map.json").read_text(encoding="utf-8"))
    return features, settings


# Project-local calendar-day cache under {sfdx_root}/cache/ (next to config/).
# Tests may set DX_SCRATCH_DEF_CATALOG_CACHE_DIR to an isolated directory.
CATALOG_CACHE_DIR_ENV = "DX_SCRATCH_DEF_CATALOG_CACHE_DIR"
CATALOG_CACHE_BASENAME = "public-config-values"
CATALOG_CACHE_FILE_RE = re.compile(
    rf"^{re.escape(CATALOG_CACHE_BASENAME)}-(\d{{4}}-\d{{2}}-\d{{2}})\.json$"
)
CATALOG_CACHE_KEEP_DAYS = 2
CATALOG_GENERATED_BY = "dx-scratch-def-configure"


def catalog_cache_dir() -> Path | None:
    """Return the project cache dir, or None when cwd is not an SF DX root.

    Default: ``{cwd}/cache`` when ``{cwd}/config`` exists. Env override is for
    tests / advanced isolation only. Does not create the directory.
    """
    override = os.environ.get(CATALOG_CACHE_DIR_ENV, "").strip()
    if override:
        return Path(override)
    if not (Path.cwd() / "config").is_dir():
        return None
    return Path.cwd() / "cache"


def _no_project_cache_warning() -> str:
    return "no project cache (cwd has no config/); catalog will not be persisted"


def _ensure_cache_dir() -> tuple[Path | None, list[str]]:
    """Create/reuse ``cache/`` for a write. Not used on the read/hit path."""
    warnings: list[str] = []
    cache_dir = catalog_cache_dir()
    if cache_dir is None:
        warnings.append(_no_project_cache_warning())
        return None, warnings
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir.resolve(), []
    except OSError as e:
        warnings.append(f"could not create cache/ ({e}); catalog will not be persisted")
        return None, warnings


def _iter_dated_cache_files(cache_dir: Path) -> list[tuple[date, Path]]:
    """Dated catalog files in ``cache_dir`` (missing dir → empty, no mkdir)."""
    found: list[tuple[date, Path]] = []
    try:
        entries = list(cache_dir.iterdir())
    except OSError:
        return found
    for p in entries:
        m = CATALOG_CACHE_FILE_RE.match(p.name)
        if not m or not p.is_file():
            continue
        try:
            found.append((date.fromisoformat(m.group(1)), p))
        except ValueError:
            continue
    return found


def _today_cache_filename(day: date | None = None) -> str:
    d = day or date.today()
    return f"{CATALOG_CACHE_BASENAME}-{d.isoformat()}.json"


def _cache_day_from_notes(notes: list[str]) -> str | None:
    """Filename date in a hit note (cache/public-config-values-YYYY-MM-DD.json)."""
    blob = " ".join(notes)
    m = re.search(
        rf"{re.escape(CATALOG_CACHE_BASENAME)}-(\d{{4}}-\d{{2}}-\d{{2}})\.json",
        blob,
    )
    return m.group(1) if m else None


def _cached_catalog_usable(features_doc: dict, settings_doc: dict) -> bool:
    """Same guards as the live fetch path — bad/thin cache is a miss."""
    from scrape_config_values import live_parse_too_thin, sanity_check

    feats = features_doc.get("features")
    by_feature = settings_doc.get("byFeature")
    if not isinstance(feats, dict) or not isinstance(by_feature, dict):
        return False
    if sanity_check(feats, by_feature):
        return False
    if live_parse_too_thin(len(feats), None):
        return False
    return True


def _load_cache_file(
    path: Path,
) -> tuple[dict, dict, list[str]] | None:
    """Parse one dated cache file; None if missing/unusable (caller may warn)."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, PermissionError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    features = data.get("features")
    settings = data.get("settings")
    if not isinstance(features, dict) or not isinstance(settings, dict):
        return None
    if not _cached_catalog_usable(features, settings):
        return None
    day_label = path.name
    m = CATALOG_CACHE_FILE_RE.match(path.name)
    if m:
        day_label = m.group(1)
    note = (
        f"using project cache file cache/{path.name} "
        f"(generated catalog for {day_label}; do not hand-edit)"
    )
    return features, settings, [note]


def read_today_catalog_cache() -> tuple[dict, dict, list[str]] | tuple[None, None, list[str]]:
    """Return today's dated cache hit, or (None, None, warnings) on miss/error.

    Does not create ``cache/``. Missing today's file is a quiet miss. No
    ``config/`` (and no env override) warns. Unusable JSON warns then misses.
    """
    warnings: list[str] = []
    cache_dir = catalog_cache_dir()
    if cache_dir is None:
        return None, None, [_no_project_cache_warning()]
    path = cache_dir / _today_cache_filename()
    if not path.is_file():
        return None, None, warnings
    loaded = _load_cache_file(path)
    if loaded is None:
        warnings.append(
            f"ignored unusable cache file cache/{path.name}; refetching live catalog"
        )
        return None, None, warnings
    return loaded


def read_newest_prior_catalog_cache() -> tuple[dict, dict, list[str]] | None:
    """Newest dated cache file that is not today and still passes sanity/thin."""
    cache_dir = catalog_cache_dir()
    if cache_dir is None:
        return None
    today = date.today()
    candidates = [(d, p) for d, p in _iter_dated_cache_files(cache_dir) if d != today]
    candidates.sort(key=lambda t: t[0], reverse=True)
    for _day, path in candidates:
        loaded = _load_cache_file(path)
        if loaded is not None:
            return loaded
    return None


def _prune_old_cache_files(cache_dir: Path) -> None:
    """Best-effort delete dated files older than CATALOG_CACHE_KEEP_DAYS."""
    cutoff = date.today() - timedelta(days=CATALOG_CACHE_KEEP_DAYS)
    for file_day, p in _iter_dated_cache_files(cache_dir):
        if file_day < cutoff:
            try:
                p.unlink()
            except OSError:
                pass


def write_catalog_cache(features_doc: dict, settings_doc: dict) -> list[str]:
    """Write today's dated cache file. Returns notes/warnings (never raises).

    Missing ``config/`` is not re-warned here — ``read_today_catalog_cache``
    already reported that miss. mkdir/write failures always warn.
    """
    warnings: list[str] = []
    cache_dir, dir_warns = _ensure_cache_dir()
    if cache_dir is None:
        warnings.extend(w for w in dir_warns if "no project cache" not in w)
        return warnings
    path = cache_dir / _today_cache_filename()
    payload = {
        "generatedBy": CATALOG_GENERATED_BY,
        "fetchedAt": date.today().isoformat(),
        "features": features_doc,
        "settings": settings_doc,
    }
    try:
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        _prune_old_cache_files(cache_dir)
        warnings.append(
            f"wrote project cache file cache/{path.name} "
            f"(generated PUBLIC catalog; do not hand-edit; safe to delete)"
        )
    except (OSError, PermissionError, TypeError, ValueError) as e:
        warnings.append(
            f"could not write cache/{path.name} ({e}); catalog still used in memory"
        )
    return warnings


def _docs_from_live_parse(
    live_f: dict[str, dict],
    live_by: dict[str, dict],
    url: str,
    parse_warns: list,
) -> tuple[dict, dict, list[str]]:
    stamp = {
        "fetchedAt": date.today().isoformat(),
        "sourceUrl": url,
        "version": "live-memory",
        "generatedBy": CATALOG_GENERATED_BY,
    }
    notes = [str(w) for w in parse_warns if w]
    notes.append(f"live PUBLIC catalog from {url} ({len(live_f)} features)")
    return (
        {
            **stamp,
            "featureCount": len(live_f),
            "features": dict(sorted(live_f.items(), key=lambda kv: kv[0].lower())),
        },
        {
            **stamp,
            "byFeature": dict(sorted(live_by.items(), key=lambda kv: kv[0].lower())),
        },
        notes,
    )


def _fetch_live_catalog() -> tuple[dict, dict, list[str]]:
    """Fetch + parse PUBLIC catalog into in-memory maps. Never writes. Raises on failure."""
    from scrape_config_values import (
        fetch_live_feed,
        live_parse_too_thin,
        parse_markdown,
        sanity_check,
    )

    text, url = fetch_live_feed()
    live_f, live_by, parse_warns = parse_markdown(text)
    err = sanity_check(live_f, live_by)
    if err:
        raise RuntimeError(f"live parse sanity_check failed: {err}")
    # Absolute thin guard only — a thin/broken parse is a fetch failure, not a merge.
    if live_parse_too_thin(len(live_f), None):
        raise RuntimeError(f"live parse too thin ({len(live_f)} features)")
    features_doc, settings_doc, notes = _docs_from_live_parse(
        live_f, live_by, url, parse_warns
    )
    if not os.environ.get(NO_EXTRA_FETCH_ENV):
        try:
            from scrape_config_values import fetch_editions

            features_doc["editions"] = fetch_editions()
        except Exception as e:  # noqa: BLE001 — editions fall back to the schema's list
            notes.append(f"edition list fetch failed ({e}); using the schema's list")
    _ensure_aliases(features_doc)
    return features_doc, settings_doc, notes


def _ensure_aliases(features_doc: dict) -> dict:
    """Product aliases are rebuilt from the catalog text, never shipped."""
    if not isinstance(features_doc.get("aliases"), dict):
        from scrape_config_values import derive_product_aliases

        features_doc["aliases"] = derive_product_aliases(features_doc)
    return features_doc


def load_runtime_catalog() -> tuple[dict, dict, list[str]]:
    features_doc, settings_doc, warnings = _load_runtime_catalog_raw()
    _ensure_aliases(features_doc)
    return features_doc, settings_doc, warnings


def _load_runtime_catalog_raw() -> tuple[dict, dict, list[str]]:
    """Live PUBLIC maps (project calendar-day cache). Snapshot last-resort.

    Never writes the skill directory or the user's config/. Never merges live
    onto the snapshot. Cache I/O warns on failure (not silent).
    On network/sanity/thin failure: newest prior project cache, else snapshot.
    """
    warnings: list[str] = []
    today_hit = read_today_catalog_cache()
    if today_hit[0] is not None:
        features, settings, notes = today_hit  # type: ignore[misc]
        return features, settings, notes
    warnings.extend(today_hit[2])

    try:
        features_doc, settings_doc, notes = _fetch_live_catalog()
    except Exception as e:  # noqa: BLE001 — fail open to prior cache / snapshot
        prior = read_newest_prior_catalog_cache()
        if prior is not None:
            features, settings, prior_notes = prior
            catalog_day = _cache_day_from_notes(prior_notes) or features.get(
                "fetchedAt"
            ) or "a previous day"
            warnings.append(
                f"live PUBLIC catalog fetch failed ({e}); "
                f"reusing prior project cache from {catalog_day} (tokens may lag)"
            )
            warnings.extend(prior_notes)
            return features, settings, warnings
        warnings.append(
            f"live PUBLIC catalog fetch failed; using shipped snapshot ({e}); "
            "offline: the catalog shipped with the skill may be out of date"
        )
        snap_f, snap_s = load_cache()
        return snap_f, snap_s, warnings

    warnings.extend(notes)
    warnings.extend(write_catalog_cache(features_doc, settings_doc))
    return features_doc, settings_doc, warnings


SCHEMA_URL = (
    "https://raw.githubusercontent.com/forcedotcom/schemas/main/"
    "project-scratch-def.schema.json"
)
SCHEMA_CACHE_BASENAME = "project-scratch-def.schema"
_SCHEMA_CACHE_FILE_RE = re.compile(
    rf"^{re.escape(SCHEMA_CACHE_BASENAME)}-(\d{{4}}-\d{{2}}-\d{{2}})\.json$"
)
# Test isolation: skip the extra live fetches (schema, edition list).
NO_EXTRA_FETCH_ENV = "DX_SCRATCH_DEF_NO_EXTRA_FETCH"


def load_snapshot_schema() -> dict:
    """The schema copy shipped with the skill — offline last resort only."""
    if not SCHEMA_PATH.is_file():
        raise FileNotFoundError(f"Missing schema: {SCHEMA_PATH}")
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _has_remote_ref(node: Any) -> bool:
    """True when any ``$ref`` points outside the document (would be fetched)."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and not ref.startswith("#"):
            return True
        return any(_has_remote_ref(v) for v in node.values())
    if isinstance(node, list):
        return any(_has_remote_ref(v) for v in node)
    return False


def _schema_usable(doc: Any) -> bool:
    # A cache file lives in the project, so it is untrusted: a remote $ref
    # would make the validator fetch an arbitrary URL.
    return (
        isinstance(doc, dict)
        and isinstance(doc.get("properties"), dict)
        and isinstance(doc.get("definitions"), dict)
        and not _has_remote_ref(doc)
    )


def _read_schema_file(path: Path) -> dict | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if _schema_usable(doc) else None


def _write_schema_cache(cache_dir: Path, doc: dict) -> None:
    """Best-effort: today's file, then drop schema files older than the keep window."""
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        today = date.today()
        # Replace, never write through a link already sitting at the cache path.
        _atomic_write_bytes(
            cache_dir / f"{SCHEMA_CACHE_BASENAME}-{today.isoformat()}.json",
            (json.dumps(doc, indent=2) + "\n").encode("utf-8"),
        )
        cutoff = today - timedelta(days=CATALOG_CACHE_KEEP_DAYS)
        for p in cache_dir.iterdir():
            m = _SCHEMA_CACHE_FILE_RE.match(p.name)
            if m and date.fromisoformat(m.group(1)) < cutoff:
                p.unlink()
    except (OSError, ValueError):
        pass


def load_schema() -> dict:
    """Today's cached schema, else live (then cached), else newest prior cache,
    else the shipped copy. Never raises for a network or cache problem."""
    cache_dir = catalog_cache_dir()
    today_file = (
        cache_dir / f"{SCHEMA_CACHE_BASENAME}-{date.today().isoformat()}.json"
        if cache_dir
        else None
    )
    if today_file is not None:
        hit = _read_schema_file(today_file)
        if hit is not None:
            return hit
    if not os.environ.get(NO_EXTRA_FETCH_ENV):
        try:
            from scrape_config_values import fetch_url

            raw, _ = fetch_url(SCHEMA_URL, timeout=15)
            live = json.loads(raw)
            if _schema_usable(live):
                if cache_dir is not None:
                    _write_schema_cache(cache_dir, live)
                return live
        except Exception:  # noqa: BLE001 — fall through to cache / shipped copy
            pass
    if cache_dir is not None and cache_dir.is_dir():
        priors = sorted(
            (p for p in cache_dir.iterdir() if _SCHEMA_CACHE_FILE_RE.match(p.name)),
            reverse=True,
        )
        for p in priors:
            hit = _read_schema_file(p)
            if hit is not None:
                return hit
    return load_snapshot_schema()


def _schema_for_validate(schema: dict) -> dict:
    """Copy schema for draft-07; do not treat the snapshot feature enum as SoT.

    Feature names/patterns in the forcedotcom snapshot lag the PUBLIC catalog.
    Catalog mapping already dropped unknown tokens; items stay ``string``.
    """
    out = deepcopy(schema)
    # Editions are checked against the live docs list, not this copy's enum.
    for container in (out.get("definitions"), out.get("properties")):
        if isinstance(container, dict) and isinstance(container.get("edition"), dict):
            if "$ref" not in container["edition"]:
                container["edition"] = {"type": "string"}
    for container in (out.get("definitions") or {}, out.get("properties") or {}):
        feats = container.get("features")
        if isinstance(feats, dict):
            feats["items"] = {"type": "string"}
    return out


def validate_against_schema(doc: dict, schema: dict) -> list[str]:
    """Draft-07 check when jsonschema is installed. Empty list if it is not.

    Missing jsonschema is not a hard fail — callers warn and continue.
    """
    if Draft7Validator is None:
        return []
    if _has_remote_ref(schema):
        return ["JSON Schema: refusing a schema with a remote $ref (not fetched)"]
    schema_use = _schema_for_validate(schema)
    # edition is not required when creating from shape (sourceOrg) or snapshot
    if doc.get("sourceOrg") or doc.get("snapshot"):
        req = list(schema_use.get("required") or [])
        schema_use["required"] = [r for r in req if r != "edition"]
    validator = Draft7Validator(schema_use)
    errs: list[str] = []
    for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path)):
        path = ".".join(str(p) for p in err.absolute_path) or "(root)"
        errs.append(f"JSON Schema: {path}: {err.message}")
    return errs


DEFAULT_OUT_NAME = "project-scratch-def.json"
# Optional alternate: config/<purpose>-scratch-def.json (not v1/v2, not bare names).
PURPOSE_OUT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*-scratch-def\.json$")
VERSIONED_OUT_RE = re.compile(r"^v\d+-scratch-def\.json$")


def _resolve_under_cwd(path: Path) -> Path:
    """Absolute resolve; relative paths are rooted at cwd."""
    path = Path(path)
    if path.expanduser().is_absolute():
        return path.expanduser().resolve()
    return (Path.cwd() / path).resolve()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def backup_path_for(dest: Path) -> Path:
    """Sibling ``*.json.bak`` next to a scratch-def (compare/rollback of prior)."""
    dest = Path(dest)
    return dest.with_name(dest.name + ".bak")


def next_backup_path(dest: Path) -> Path:
    """First write keeps the original in ``.bak``; later writes roll ``.bak.prev``.

    The original must survive repeated edits, so an existing ``.bak`` is never
    replaced; the last pre-edit state goes to ``.bak.prev`` instead.
    """
    bak = backup_path_for(dest)
    # A link at .bak goes to write_backup, which refuses it.
    if not bak.exists() or bak.is_symlink():
        return bak
    return bak.with_name(bak.name + ".prev")


def json_style_of(text: str) -> tuple[Any, str]:
    """(indent, trailing) of an existing file so a rewrite keeps its layout."""
    m = re.search(r"^([ \t]+)\S", text, re.M)
    indent: Any = 2
    if m:
        indent = "\t" if m.group(1).startswith("\t") else len(m.group(1))
    if text.endswith("\n\n"):
        trailing = "\n\n"
    else:
        trailing = "\n" if text.endswith("\n") else ""
    return indent, trailing


def assert_no_symlinks_on_path(path: Path, *, label: str) -> list[str]:
    """Refuse if any lexical path component under cwd is a symlink."""
    path = Path(path)
    if path.expanduser().is_absolute():
        return []
    cur = Path.cwd()
    for part in path.parts:
        cur = cur / part
        if cur.is_symlink():
            return [
                f"{label} must not be a symlink (or pass through one): {cur.name}"
            ]
    return []


def write_backup(src: Path, bak: Path) -> list[str]:
    """Plain copy of ``src`` to sibling ``.bak`` (replace existing ``.bak``).

    Symlinks are refused. ``shutil.copy2`` preserves mode. Refine risk is
    covered by ``--out`` must equal ``--base`` plus optional ``baseSha256``.
    """
    src = Path(src)
    bak = Path(bak)
    if bak.is_symlink():
        return [
            f"backup path must not be a symlink — remove {bak.name} and retry"
        ]
    if src.is_symlink():
        return ["scratch-def path must not be a symlink"]
    try:
        if bak.exists() or bak.is_symlink():
            bak.unlink()
        shutil.copy2(src, bak)
    except OSError as e:
        return [f"cannot write backup {bak.name}: {e}"]
    return []


def assert_safe_config_scratch_def_path(path: Path) -> list[str]:
    """Shape-only: relative ``config/<default|purpose>-scratch-def.json`` under cwd.

    Shared by ``--out`` and ``--base``. Never creates ``config/``. Symlinks are
    refused on ``config/`` and on every path component.
    """
    errs: list[str] = []
    path = Path(path)
    name = path.name
    config_dir = Path.cwd() / "config"
    if config_dir.is_symlink():
        errs.append("config/ must not be a symlink")
    if not config_dir.is_dir():
        errs.append(
            "config/ does not exist under the current working directory. "
            "Ask the user for the Salesforce DX project root that already "
            "contains config/ (where they intend to create scratch orgs). "
            "Do not create config/."
        )
    errs.extend(assert_no_symlinks_on_path(path, label="scratch-def path"))
    if path.expanduser().is_absolute():
        errs.append(
            "path must be relative under config/ as "
            "config/project-scratch-def.json (got an absolute path)"
        )
    elif config_dir.is_dir() and not config_dir.is_symlink():
        resolved = (Path.cwd() / path).resolve()
        want_parent = config_dir.resolve()
        if resolved.parent != want_parent:
            errs.append(
                "path must be under config/ as config/project-scratch-def.json "
                f"(got parent '{path.parent.name or path.parent}')"
            )
    is_default = name == DEFAULT_OUT_NAME
    if not is_default and (
        VERSIONED_OUT_RE.match(name) or not PURPOSE_OUT_RE.match(name)
    ):
        errs.append(
            f"name '{name}' must be {DEFAULT_OUT_NAME} or purpose-named "
            "<purpose>-scratch-def.json (not v1/v2, *.bak, or arbitrary filenames)"
        )
    return errs


def assert_safe_base_path(base: Path) -> list[str]:
    """``--base`` must be a safe existing config scratch-def path."""
    errs = assert_safe_config_scratch_def_path(base)
    if errs:
        return errs
    try:
        resolved = _resolve_under_cwd(base)
    except OSError:
        return ["base path could not be resolved"]
    if not resolved.is_file():
        return ["base scratch-def not found under config/"]
    return []


def assert_safe_output_path(
    dest: Path, *, base: Path | None = None
) -> list[str]:
    """Require relative config/project-scratch-def.json (default) or purpose-named.

    Generate (no ``base``): default path may overwrite on confirm; purpose-named
    alternates must be new files (no clobber). Refine (``base`` set): ``--out``
    must resolve to the same path as ``--base`` — never write a file the user
    did not see diffed. Never create ``config/``.
    """
    errs = assert_safe_config_scratch_def_path(dest)
    dest = Path(dest)
    name = dest.name
    is_default = name == DEFAULT_OUT_NAME
    try:
        exists = _resolve_under_cwd(dest).exists()
    except OSError:
        exists = dest.exists()
    if base is not None:
        try:
            same_as_base = _resolve_under_cwd(dest) == _resolve_under_cwd(base)
        except OSError:
            same_as_base = False
        if not same_as_base:
            errs.append(
                "refine apply requires --out to equal --base "
                f"(previewed {base}, refusing write to {dest})"
            )
        return errs
    if exists and not is_default:
        errs.append(
            f"refusing to overwrite existing file '{dest}'. "
            f"Use {DEFAULT_OUT_NAME} (overwrite on confirm), a new purpose-named "
            "path, or refine in place with --base equal to --out "
            "(refine keeps a .bak of the prior file)."
        )
    return errs


def suggest_purpose_path(doc: dict) -> str:
    """Default INT-7.1 path: config/project-scratch-def.json.

    doc is accepted for API compatibility with callers that pass the draft.
    """
    _ = doc
    return f"config/{DEFAULT_OUT_NAME}"


def suggest_purpose_named_alternate(doc: dict) -> str:
    """Optional purpose-named alternate under config/ (not the default write path).

    Purpose segment is always lowercased so it matches PURPOSE_OUT_RE
    (shape/snapshot org-id tails often contain uppercase hex).
    """
    parts: list[str] = []
    if doc.get("snapshot"):
        parts.append(f"snapshot-{_slug(str(doc['snapshot']))}")
    elif doc.get("sourceOrg"):
        oid = str(doc["sourceOrg"])
        tail = oid[-6:] if len(oid) >= 6 else oid
        parts.append(f"shape-{_slug(tail)}")
    for feat in (doc.get("features") or [])[:3]:
        parts.append(_slug(str(feat).split(":", 1)[0]))
    if doc.get("edition") and not doc.get("snapshot") and not doc.get("sourceOrg"):
        parts.insert(0, _slug(str(doc["edition"])))
    if not parts:
        parts.append("scratch")
    purpose = "-".join(parts)[:80].strip("-")
    return f"config/{purpose}-scratch-def.json"


def _slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "x"


def suggest_org_names(base: str | None, n: int = 3) -> list[str]:
    """Suggest n alternative orgName values (no live uniqueness check)."""
    if not base:
        base = "scratch-org"
    cleaned, _ = rewrite_org_name(base)
    cleaned = cleaned or "scratch-org"
    # keep ≤40 including suffix
    stems = []
    for suffix in ("-dev", "-sbx", "-demo"):
        stem = cleaned
        if len(stem) + len(suffix) > 40:
            stem = stem[: 40 - len(suffix)].rstrip("-")
        stems.append(f"{stem}{suffix}")
    return stems[:n]


def _index_features(features_doc: dict) -> dict[str, dict]:
    """Lowercase name → feature entry."""
    out = {}
    for name, entry in features_doc.get("features", {}).items():
        out[name.lower()] = entry
    return out


def _synonym_index(features_doc: dict) -> dict[str, list[str]]:
    """Lowercase synonym / name → sorted canonical names (collisions preserved).

    Live catalogs often put the same derived phrase (e.g. ``sales cloud``) on
    more than one feature. Callers must drop + warn when ``len(hits) > 1`` —
    last-write-wins silently picked the wrong feature.
    """
    idx: dict[str, set[str]] = {}
    for name, entry in features_doc.get("features", {}).items():
        if not isinstance(entry, dict):
            continue
        idx.setdefault(name.lower(), set()).add(name)
        for syn in entry.get("synonyms") or []:
            idx.setdefault(str(syn).lower(), set()).add(name)
    return {k: sorted(v) for k, v in idx.items()}


def closest_feature(token: str, features_doc: dict, cutoff: float = 0.85) -> str | None:
    names = list(features_doc.get("features", {}).keys())
    matches = get_close_matches(token, names, n=1, cutoff=cutoff)
    if matches:
        return matches[0]
    # also try against lowercased
    lower_map = {n.lower(): n for n in names}
    matches = get_close_matches(token.lower(), list(lower_map.keys()), n=1, cutoff=cutoff)
    return lower_map[matches[0]] if matches else None


def load_product_aliases(features_doc: dict | None) -> dict:
    """Product-name aliases built from the catalog text (``aliases``: lowercase
    phrase → list of catalog feature names). Read from the catalog doc (cached
    with it); derived in memory when the doc predates aliases."""
    if not isinstance(features_doc, dict):
        return {}
    return {"aliases": _ensure_aliases(features_doc)["aliases"]}


def map_feature_token(raw: str, features_doc: dict) -> tuple[str | None, list[str]]:
    """Map a raw feature string to a canonical emit token (Name or Name:N).

    Returns (canonical_or_None, warnings).
    """
    warnings: list[str] = []
    raw = (raw or "").strip()
    if not raw:
        return None, ["empty feature token dropped"]

    quantity: int | None = None
    base = raw
    if ":" in raw:
        base, _, rest = raw.partition(":")
        base = base.strip()
        rest = rest.strip()
        if rest:
            try:
                quantity = int(rest)
            except ValueError:
                warnings.append(f"non-integer quantity on '{raw}' — dropped")
                return None, warnings

    by_name = _index_features(features_doc)
    syn = _synonym_index(features_doc)

    entry = by_name.get(base.lower())
    if entry is None:
        syn_hits = syn.get(base.lower()) or []
        if len(syn_hits) == 1:
            entry = by_name[syn_hits[0].lower()]
        elif len(syn_hits) > 1:
            warnings.append(
                f"ambiguous feature phrase '{raw}' — dropped "
                f"(candidates: {', '.join(syn_hits)}). "
                "Use an exact catalog name or listed synonym."
            )
            return None, warnings
        else:
            from scrape_config_values import phrase_match_features

            phrase_hits = phrase_match_features(base, features_doc)
            if len(phrase_hits) == 1:
                entry = by_name[phrase_hits[0].lower()]
            elif len(phrase_hits) > 1:
                warnings.append(
                    f"ambiguous feature phrase '{raw}' — dropped "
                    f"(candidates: {', '.join(phrase_hits)}). "
                    "Use an exact catalog name or listed synonym."
                )
                return None, warnings
            else:
                near = closest_feature(base, features_doc)
                if near:
                    warnings.append(
                        f"unknown feature '{raw}' — dropped this write (closest: {near}). "
                        "Not in the PUBLIC catalog."
                    )
                else:
                    warnings.append(
                        f"unknown feature '{raw}' — dropped this write. "
                        "Not in the PUBLIC catalog."
                    )
                return None, warnings

    name = entry["name"]
    if entry.get("quantified"):
        qmeta = entry.get("quantity") or {}
        if quantity is None:
            warnings.append(
                f"'{name}' is quantified (Name:N) but no quantity was given — dropped"
            )
            return None, warnings
        qmin = qmeta.get("min")
        qmax = qmeta.get("max")
        if qmin is None and qmax is None:
            warnings.append(
                f"'{name}:{quantity}' accepted but quantity bounds are unknown "
                "in the catalog — not bounds-checked"
            )
        if qmin is not None and quantity < qmin:
            warnings.append(f"'{name}:{quantity}' below min {qmin} — dropped")
            return None, warnings
        if qmax is not None and quantity > qmax:
            warnings.append(f"'{name}:{quantity}' above max {qmax} — dropped")
            return None, warnings
        return f"{name}:{quantity}", warnings

    if quantity is not None:
        warnings.append(
            f"'{name}' is not quantified; ignoring quantity {quantity}"
        )
    return name, warnings


def expand_feature_tokens(
    raw: str, features_doc: dict
) -> tuple[list[str], list[str]]:
    """Map one raw feature string to canonical tokens, expanding product aliases.

    An exact catalog name wins; otherwise a catalog-derived alias expands to
    every feature it lists (each validated against the catalog); otherwise the
    single-token path (which drops and names the candidates on a tie).
    """
    aliases = load_product_aliases(features_doc)
    phrase, _, user_qty = (raw or "").partition(":")
    phrase, user_qty = phrase.strip().lower(), user_qty.strip()
    targets = (aliases.get("aliases") or {}).get(phrase)
    by_name = _index_features(features_doc)
    # A phrase one feature already lists as a synonym is that feature's, not an alias's.
    own = _synonym_index(features_doc).get(phrase) or []
    if isinstance(targets, list) and targets and phrase not in by_name and len(own) != 1:
        tokens: list[str] = []
        warnings: list[str] = []
        quantified = {
            str(t) for t in targets if (by_name.get(str(t).lower()) or {}).get("quantified")
        }
        if user_qty and not quantified:
            warnings.append(
                f"product alias '{phrase}' is not quantified; ignoring quantity "
                f"{user_qty}"
            )
        for target in map(str, targets):
            if user_qty and target in quantified:
                target = f"{target}:{user_qty}"
            mapped, w = map_feature_token(target, features_doc)
            if mapped is None:
                warnings.append(
                    f"product alias '{phrase}' lists '{target}', which could not "
                    "be mapped — skipping that token"
                )
            elif mapped not in tokens:
                tokens.append(mapped)
            warnings.extend(w)
        from scrape_config_values import phrase_match_features

        others = [n for n in phrase_match_features(phrase, features_doc) if n not in tokens]
        if tokens and others:
            warnings.append(
                f"'{phrase}' resolved to {', '.join(tokens)} from the catalog text; "
                f"also matched, not added: {', '.join(others)} — ask if they want any"
            )
        return tokens, warnings
    mapped, w = map_feature_token(raw, features_doc)
    return ([mapped] if mapped else []), w


def rewrite_org_name(name: str | None) -> tuple[str | None, list[str]]:
    """Rewrite reserved My Domain tokens in orgName; return (value, warnings)."""
    if name is None:
        return None, []
    warnings: list[str] = []
    original = name
    s = name.strip()
    # collapse whitespace → hyphen for my-domain-ish safety when spaces present
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-{2,}", "-", s)  # no double hyphens
    s = s.strip("-")  # no trailing/leading hyphen
    if len(s) > 40:
        s = s[:40].rstrip("-")
        warnings.append("orgName truncated to 40 chars")
    # Strip reserved tokens (hyphen/start/end), never substrings of a larger word.
    while True:
        match = _RESTRICTED_ORGNAME_RE.search(s)
        if not match:
            break
        warnings.append(
            f"orgName removed restricted word '{match.group(1).lower()}'"
        )
        s = _RESTRICTED_ORGNAME_RE.sub("", s, count=1)
        s = re.sub(r"-{2,}", "-", s).strip("-")
        s = s or "scratch-org"
    if s != original:
        warnings.append(f"orgName rewrite: '{original}' → '{s}'")
    return s, warnings


def _match_settings_category_key(settings: dict, category: str) -> str | None:
    """Return the on-disk category key matching ``category`` case-insensitively."""
    if not isinstance(settings, dict) or not isinstance(category, str):
        return None
    if category in settings:
        return category
    lower = category.lower()
    for key in settings:
        if isinstance(key, str) and key.lower() == lower:
            return key
    return None


def resolve_settings_path(
    root: dict, path: str, *, create: bool = False
) -> tuple[list[tuple[dict, str]], dict | None, str | None]:
    """Walk a dotted settings path with case-insensitive category matching.

    Returns ``(parents, leaf_parent, leaf_key)``. ``parents`` is the chain of
    ``(dict, key)`` used to reach ``leaf_parent``. When ``create`` is True,
    missing intermediate objects are created (reusing an existing category key
    casing when present). When the path cannot be resolved and ``create`` is
    False, returns ``([], None, None)``.
    """
    path = normalize_settings_path(path)
    parts = path.split(".")
    if not parts or not parts[-1]:
        return [], None, None
    parents: list[tuple[dict, str]] = []
    cur = root
    for i, part in enumerate(parts[:-1]):
        if not isinstance(cur, dict):
            return [], None, None
        key = part
        if i == 0:
            matched = _match_settings_category_key(cur, part)
            if matched is not None:
                key = matched
            elif not create:
                return [], None, None
        elif part not in cur:
            if not create:
                return [], None, None
            key = part
        if key not in cur or not isinstance(cur.get(key), dict):
            if not create:
                return [], None, None
            cur[key] = {}
        parents.append((cur, key))
        cur = cur[key]
    if not isinstance(cur, dict):
        return [], None, None
    return parents, cur, parts[-1]


def set_by_path(
    root: dict,
    path: str,
    value: Any,
    *,
    preserve_existing_category_case: bool = True,
) -> None:
    """Set a dotted settings leaf; reuse existing UpperCamel category keys by default."""
    _ = preserve_existing_category_case  # always preserve via resolve_settings_path
    _parents, leaf_parent, leaf_key = resolve_settings_path(
        root, path, create=True
    )
    if leaf_parent is None or leaf_key is None:
        return
    leaf_parent[leaf_key] = value


def delete_by_path(root: dict, path: str) -> bool:
    """Delete a dotted settings leaf; prune empty parents. Category match is case-insensitive."""
    parents, leaf_parent, leaf_key = resolve_settings_path(
        root, path, create=False
    )
    if leaf_parent is None or leaf_key is None or leaf_key not in leaf_parent:
        return False
    del leaf_parent[leaf_key]
    for parent, key in reversed(parents):
        child = parent.get(key)
        if isinstance(child, dict) and not child:
            del parent[key]
        else:
            break
    return True


def on_disk_settings_path(root: dict, path: str) -> str | None:
    """Return the dotted path using on-disk category casing, or None if missing."""
    parents, leaf_parent, leaf_key = resolve_settings_path(
        root, path, create=False
    )
    if leaf_parent is None or leaf_key is None or leaf_key not in leaf_parent:
        return None
    parts = [key for _parent, key in parents] + [leaf_key]
    return ".".join(parts)


def deep_merge_dict(dst: dict, src: dict) -> dict:
    """In-place deep merge of ``src`` into ``dst``; returns ``dst``."""
    for key, val in src.items():
        if isinstance(val, dict) and isinstance(dst.get(key), dict):
            deep_merge_dict(dst[key], val)
        else:
            dst[key] = deepcopy(val)
    return dst


def expand_settings_delta(set_settings: dict) -> tuple[dict, list[str]]:
    """Expand dotted top-level keys into nested settings; lowerCamel categories.

    Agents may send either nested objects or dotted leaves such as
    ``{"lightningExperienceSettings.enableS1DesktopEnabled": true}``.
    """
    warnings: list[str] = []
    expanded: dict = {}
    for key, val in set_settings.items():
        if isinstance(key, str) and "." in key:
            set_by_path(expanded, key, deepcopy(val))
            continue
        nk = lower_camel_settings_key(key) if isinstance(key, str) else key
        if nk != key and isinstance(key, str):
            warnings.append(
                f"settings key '{key}' rewritten to '{nk}' "
                "(scratch-def uses lower camelCase, not Metadata API UpperCamel)"
            )
        if nk in expanded and isinstance(expanded[nk], dict) and isinstance(val, dict):
            deep_merge_dict(expanded[nk], deepcopy(val))
        else:
            expanded[nk] = deepcopy(val)
    return expanded, warnings


def merge_settings_preserving_category_case(dst: dict, src: dict) -> None:
    """Deep-merge ``src`` into ``dst``, writing into existing category casing when present."""
    for cat, val in src.items():
        if not isinstance(cat, str):
            dst[cat] = deepcopy(val)
            continue
        matched = _match_settings_category_key(dst, cat)
        key = matched if matched is not None else cat
        if isinstance(val, dict) and isinstance(dst.get(key), dict):
            deep_merge_dict(dst[key], val)
        else:
            dst[key] = deepcopy(val)


def lower_camel_settings_key(key: str) -> str:
    """Scratch-def settings categories are lower camelCase (not Metadata UpperCamel)."""
    if not key or not isinstance(key, str):
        return key
    if key[0].isupper():
        return key[0].lower() + key[1:]
    return key


def normalize_settings_path(path: str) -> str:
    if not path or "." not in path:
        return lower_camel_settings_key(path)
    cat, rest = path.split(".", 1)
    return f"{lower_camel_settings_key(cat)}.{rest}"


def normalize_settings_tree(settings: dict | None) -> tuple[dict, list[str]]:
    """Rewrite top-level settings keys to lower camelCase; warn on renames."""
    warnings: list[str] = []
    if not isinstance(settings, dict):
        return {}, warnings
    out: dict = {}
    for k, v in settings.items():
        nk = lower_camel_settings_key(k)
        if nk != k:
            warnings.append(
                f"settings key '{k}' rewritten to '{nk}' "
                "(scratch-def uses lower camelCase, not Metadata API UpperCamel)"
            )
        if nk in out and isinstance(out[nk], dict) and isinstance(v, dict):
            out[nk] = {**out[nk], **v}
        else:
            out[nk] = v
    return out, warnings


def enrich_feature_dependencies(
    kept: list[str], features_doc: dict
) -> tuple[list[str], list[str]]:
    """Auto-add cache `dependsOnFeatures` siblings (PUBLIC docs co-requirements)."""
    warnings: list[str] = []
    by_name = _index_features(features_doc)
    out = list(kept)
    # Fixpoint: newly added siblings may themselves declare dependsOnFeatures.
    changed = True
    while changed:
        changed = False
        present = {f.split(":", 1)[0].lower() for f in out}
        for feat in list(out):
            base = feat.split(":", 1)[0]
            entry = by_name.get(base.lower())
            if not entry:
                continue
            for dep in entry.get("dependsOnFeatures") or []:
                if not isinstance(dep, str) or not dep.strip():
                    continue
                if dep.split(":", 1)[0].lower() in present:
                    continue
                mapped, w = map_feature_token(dep, features_doc)
                warnings.extend(w)
                if mapped and mapped.split(":", 1)[0].lower() not in present:
                    out.append(mapped)
                    present.add(mapped.split(":", 1)[0].lower())
                    warnings.append(
                        f"added sibling feature {mapped} required by {base}"
                    )
                    changed = True
    return out, warnings


def _settings_path_present(settings: dict, path: str) -> tuple[bool, Any]:
    """Return (found, value) for a dotted path, matching category keys case-insensitively."""
    _parents, leaf_parent, leaf_key = resolve_settings_path(
        settings, path, create=False
    )
    if leaf_parent is None or leaf_key is None or leaf_key not in leaf_parent:
        return False, None
    return True, leaf_parent[leaf_key]


def enrich_settings(
    features: list[str],
    settings: dict | None,
    settings_map: dict,
    *,
    rewrite_existing_keys: bool = True,
) -> tuple[dict, list[str]]:
    """Deep-merge required settings for each kept feature.

    ``rewrite_existing_keys=False`` (refine): leave hand-written category casing
    alone and only add missing required leaves for the given features.
    """
    warnings: list[str] = []
    if rewrite_existing_keys:
        out, nw = normalize_settings_tree(
            settings if isinstance(settings, dict) else {}
        )
        warnings.extend(nw)
    else:
        out = deepcopy(settings) if isinstance(settings, dict) else {}
    by_feature = settings_map.get("byFeature") or {}
    for feat in features:
        base = feat.split(":", 1)[0]
        entry = _by_feature_entry(by_feature, base)
        if not entry:
            continue
        for req in entry.get("required") or []:
            path = normalize_settings_path(req["path"])
            example = req.get("example", True)
            found, cur_val = _settings_path_present(out, path)
            preserve = not rewrite_existing_keys
            if not found:
                set_by_path(
                    out,
                    path,
                    example,
                    preserve_existing_category_case=preserve,
                )
                warnings.append(f"enriched required setting {path} for {base}")
            elif cur_val != example:
                # Required cache value wins — a false/wrong leaf would disable the feature.
                # Prefer writing the canonical path; leave a mistyped sibling alone.
                set_by_path(
                    out,
                    path,
                    example,
                    preserve_existing_category_case=preserve,
                )
                warnings.append(
                    f"overrode conflicting setting {path} to required {example!r} for {base}"
                )
    return out, warnings


def validate_object_settings(obj: Any, errors: list[str], warnings: list[str]) -> dict | None:
    """Normalize objectSettings shape; value legality is owned by create."""
    if obj is None:
        return None
    if not isinstance(obj, dict):
        errors.append(
            f"objectSettings must be an object map (got {type(obj).__name__})"
        )
        return None
    if not obj:
        return None
    out: dict = {}
    for raw_key, raw_val in obj.items():
        key = str(raw_key)
        nk = key.lower()
        if nk != key:
            warnings.append(
                f"objectSettings key '{key}' rewritten to '{nk}' "
                "(object names are lowercase in scratch-defs)"
            )
        if not isinstance(raw_val, dict):
            errors.append(
                f"objectSettings.{nk} must be an object with sharingModel "
                "and/or defaultRecordType"
            )
            continue
        entry: dict = {}
        allowed = {"sharingModel", "defaultRecordType"}
        unknown = sorted(set(raw_val) - allowed)
        if unknown:
            warnings.append(
                f"objectSettings.{nk} ignoring unknown keys {unknown} — "
                "create validates sharingModel / defaultRecordType"
            )
        sm = raw_val.get("sharingModel")
        if sm is not None:
            if isinstance(sm, str) and sm.strip():
                entry["sharingModel"] = sm.strip()
            else:
                warnings.append(
                    f"objectSettings.{nk}.sharingModel ignored (non-string/empty); "
                    "create validates allowed values"
                )
        drt = raw_val.get("defaultRecordType")
        if drt is not None:
            if isinstance(drt, str) and drt.strip():
                entry["defaultRecordType"] = drt.strip()
            else:
                warnings.append(
                    f"objectSettings.{nk}.defaultRecordType ignored "
                    "(non-string/empty); create validates allowed values"
                )
        if entry:
            if nk in out:
                out[nk] = {**out[nk], **entry}
            else:
                out[nk] = entry
        elif not unknown:
            warnings.append(
                f"objectSettings.{nk} has no sharingModel/defaultRecordType — omitted"
            )
    return out or None


def coerce_has_sample_data(val: Any) -> tuple[Any, list[str]]:
    if isinstance(val, str) and val.lower() in ("true", "false"):
        return val.lower() == "true", [f'hasSampleData coerced from string "{val}"']
    return val, []


def _strip_org_preferences(
    out: dict, errors: list[str], warnings: list[str]
) -> None:
    if "orgPreferences" in out:
        del out["orgPreferences"]
        warnings.append(
            "dropped top-level orgPreferences; keep settings only "
            "(SignupDuplicateSettingsSpecifiedError)"
        )


def _normalize_base_and_edition(
    out: dict, errors: list[str], warnings: list[str], editions: set[str]
) -> None:
    has_source_org = bool(out.get("sourceOrg"))
    has_snapshot = bool(out.get("snapshot"))
    if has_source_org and has_snapshot:
        errors.append(
            "sourceOrg and snapshot are mutually exclusive — keep only one base"
        )
    if out.get("template"):
        errors.append(
            "template field refused — for org shape use sourceOrg (after listing "
            "via dx-org-shape-manage); for snapshot use snapshot (via "
            "dx-org-snapshot-manage). Pure shape/snapshot create: hand off those skills."
        )

    edition = out.get("edition")
    if has_source_org or has_snapshot:
        if edition in ("", None):
            out.pop("edition", None)
        elif _illegal_edition(edition, editions):
            errors.append(_illegal_edition(edition, editions))
        else:
            warnings.append(
                "edition is usually omitted when using sourceOrg/snapshot — "
                "kept because you set it"
            )
    else:
        if edition is None or edition == "":
            out["edition"] = "Developer"
            warnings.append("edition omitted — defaulted to Developer")
        elif _illegal_edition(edition, editions):
            errors.append(_illegal_edition(edition, editions))

    if "hasSampleData" in out:
        coerced, w = coerce_has_sample_data(out["hasSampleData"])
        out["hasSampleData"] = coerced
        warnings.extend(w)


def _map_kept_features(
    out: dict, features_doc: dict, warnings: list[str]
) -> list[str]:
    kept: list[str] = []
    seen: set[str] = set()
    for raw in out.get("features") or []:
        if not isinstance(raw, str):
            warnings.append(f"non-string feature {raw!r} — dropped")
            continue
        tokens, w = expand_feature_tokens(raw, features_doc)
        warnings.extend(w)
        for mapped in tokens:
            if mapped not in seen:
                kept.append(mapped)
                seen.add(mapped)
    if "features" in out or kept:
        out["features"] = kept
    return kept


def _warn_edition_and_entitlement(
    kept: list[str],
    out: dict,
    features_doc: dict,
    warnings: list[str],
) -> None:
    by_name = _index_features(features_doc)
    edition = out.get("edition")
    for feat in kept:
        base = feat.split(":", 1)[0]
        entry = by_name.get(base.lower())
        if not entry:
            continue
        notes = entry.get("editionNotes")
        if notes and edition:
            if "Not available" in notes:
                warnings.append(
                    f"{base}: {notes} — suggest upgrading edition, or drop this "
                    "feature if edition is a hard constraint"
                )
            elif (
                edition in ("Group", "Professional", "Partner Group", "Partner Professional")
                and "Enterprise" in notes
                and edition.split()[-1] not in notes
            ):
                warnings.append(
                    f"{base}: may require a higher edition than {edition} "
                    f"({notes}). Suggest upgrading edition, or drop the feature "
                    "if edition is a hard constraint"
                )
        # Do not warn on bare "license" in PUBLIC blurbs — those are product
        # licenses, not Dev Hub. Create-time entitlement stays with dx-org-manage.


def _apply_orgname_and_namespace(
    out: dict, errors: list[str], warnings: list[str]
) -> list[str]:
    """orgName token rewrite + optional My Domain name suggestions."""
    if "orgName" in out:
        rewritten, w = rewrite_org_name(out.get("orgName"))
        warnings.extend(w)
        if rewritten:
            out["orgName"] = rewritten
        else:
            del out["orgName"]

    # namespace: pass through unchanged — Dev Hub / create owns validity.

    suggestions: list[str] = []
    if out.get("orgName"):
        suggestions = suggest_org_names(out["orgName"])
        warnings.append(
            "if My Domain is taken at create time, try: "
            f"{', '.join(suggestions)}"
        )
    return suggestions


def _schema_gate(
    out: dict,
    errors: list[str],
    warnings: list[str],
    *,
    baseline: dict | None = None,
) -> None:
    """Schema-check ``out``. With ``baseline`` (refine), errors the base file
    already had are warnings — only errors the delta introduced block."""
    skip = any(
        "template field refused" in e or "shape/snapshot-only def refused" in e
        for e in errors
    )
    if skip:
        return
    if Draft7Validator is None:
        warnings.append(JSONSCHEMA_MISSING_WARNING)
        return
    try:
        schema = load_schema()
        found = validate_against_schema(out, schema)
        if baseline is not None:
            known = set(validate_against_schema(baseline, schema))
            warnings.extend(f"pre-existing in base: {e}" for e in found if e in known)
            found = [e for e in found if e not in known]
        errors.extend(found)
    except FileNotFoundError as e:
        errors.append(f"JSON Schema: {e}")
    except Exception as e:  # noqa: BLE001 — do not block write on validator crash
        warnings.append(f"JSON Schema: validator failed to load/run ({e}); skipped")


def _is_hard_fail(errors: list[str]) -> bool:
    """Any error refuses apply. Warnings are the write-with-notes channel."""
    return bool(errors)


def validate_and_enrich(doc: dict, features_doc: dict, settings_map: dict) -> dict:
    """Validate, enrich, and return the CLI result envelope."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(doc, dict):
        kind = type(doc).__name__
        errors.append(f"scratch-def draft must be a JSON object (got {kind})")
        return {
            "ok": False,
            "document": {},
            "errors": errors,
            "warnings": [],
            "suggestedPath": f"config/{DEFAULT_OUT_NAME}",
            "confirmCard": {"errors": errors, "warnings": [], "features": []},
        }
    out = deepcopy(doc)
    if not _has_generate_intent(out):
        errors.append(
            "underspecified def refused — provide edition and/or features, "
            "or sourceOrg/snapshot with features to layer"
        )

    _strip_org_preferences(out, errors, warnings)
    _normalize_base_and_edition(out, errors, warnings, catalog_editions(features_doc))
    kept = _map_kept_features(out, features_doc, warnings)
    kept, dep_w = enrich_feature_dependencies(kept, features_doc)
    warnings.extend(dep_w)
    if "features" in out or kept:
        out["features"] = kept

    if (
        (out.get("sourceOrg") or out.get("snapshot"))
        and not kept
        and not out.get("settings")
    ):
        errors.append(
            "shape/snapshot-only def refused — hand off to dx-org-shape-manage / "
            "dx-org-snapshot-manage with context. To layer features on a shape/snapshot, "
            "resolve sourceOrg/snapshot then add features[] and re-run."
        )

    _warn_edition_and_entitlement(kept, out, features_doc, warnings)

    raw_settings = out.get("settings")
    if raw_settings is not None and not isinstance(raw_settings, dict):
        errors.append(
            f"settings must be a JSON object (got {type(raw_settings).__name__})"
        )
        del out["settings"]
        raw_settings = None

    settings, w = enrich_settings(kept, raw_settings, settings_map)
    warnings.extend(w)
    if settings:
        out["settings"] = settings
    elif "settings" in out and not out["settings"]:
        del out["settings"]

    if "objectSettings" in out:
        cleaned = validate_object_settings(out.get("objectSettings"), errors, warnings)
        if cleaned is None:
            del out["objectSettings"]
        else:
            out["objectSettings"] = cleaned

    org_name_suggestions = _apply_orgname_and_namespace(out, errors, warnings)
    _schema_gate(out, errors, warnings)
    suggested_path = suggest_purpose_path(out)
    settings_for_card = out.get("settings") if isinstance(out.get("settings"), dict) else {}

    return {
        "ok": not _is_hard_fail(errors),
        "document": out,
        "errors": errors,
        "warnings": warnings,
        "suggestedPath": suggested_path,
        "confirmCard": {
            "edition": out.get("edition"),
            "features": out.get("features") or [],
            "settingsPaths": sorted(p for p, _ in _flatten(settings_for_card)),
            "orgName": out.get("orgName"),
            "orgNameSuggestions": org_name_suggestions,
            "sourceOrg": out.get("sourceOrg"),
            "snapshot": out.get("snapshot"),
            "suggestedPath": suggested_path,
            "warnings": warnings,
            "errors": errors,
        },
    }


def _flatten(obj: dict, prefix: str = "") -> list[tuple[str, Any]]:
    if not isinstance(obj, dict):
        return []
    out: list[tuple[str, Any]] = []
    for k, v in obj.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.extend(_flatten(v, path))
        else:
            out.append((path, v))
    return out


def _has_generate_intent(doc: dict) -> bool:
    if doc.get("edition") not in (None, ""):
        return True
    feats = doc.get("features")
    if isinstance(feats, list) and feats:
        return True
    if doc.get("sourceOrg") or doc.get("snapshot"):
        return True
    if doc.get("settings") not in (None, {}):
        return True
    if doc.get("objectSettings") not in (None, {}):
        return True
    if doc.get("orgName") not in (None, ""):
        return True
    if doc.get("namespace") not in (None, ""):
        return True
    return False


def _load_draft_text(text: str) -> tuple[dict | None, str | None]:
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        return None, f"JSON parse error: {e}"
    if not isinstance(doc, dict):
        kind = type(doc).__name__
        return None, f"scratch-def draft must be a JSON object (got {kind})"
    return doc, None


def _load_draft(path: Path) -> tuple[dict | None, str | None]:
    try:
        return _load_draft_text(path.read_text(encoding="utf-8"))
    except OSError as e:
        return None, f"cannot read draft file: {e}"


def _resolve_draft(
    *,
    file: Path | None = None,
    json_text: str | None = None,
    allow_stdin: bool = True,
) -> tuple[dict | None, str | None]:
    """Load draft from --json, --file, or stdin (agent keeps draft in context)."""
    if file is not None and json_text is not None:
        return None, "pass only one of --file or --json"
    if json_text is not None:
        return _load_draft_text(json_text)
    if file is not None:
        return _load_draft(file)
    if allow_stdin and not sys.stdin.isatty():
        return _load_draft_text(sys.stdin.read())
    return (
        None,
        "draft required: pass --json '...', --file PATH, or pipe JSON on stdin",
    )


_AMBIGUOUS_RE = re.compile(
    r"ambiguous feature phrase '([^']*)' — dropped \(candidates: ([^)]*)\)"
)


def _ambiguous_phrases(warnings: list[str]) -> list[dict]:
    """Structured form of tie warnings so the agent asks the user to pick."""
    found: list[dict] = []
    for w in warnings:
        m = _AMBIGUOUS_RE.search(str(w))
        if m:
            found.append(
                {
                    "phrase": m.group(1),
                    "candidates": [c.strip() for c in m.group(2).split(",") if c.strip()],
                }
            )
    return found


def _merge_catalog_warnings(result: dict, catalog_warnings: list[str]) -> dict:
    result["warnings"] = list(catalog_warnings) + list(result.get("warnings") or [])
    ambiguous = _ambiguous_phrases(result["warnings"])
    if ambiguous:
        result["ambiguous"] = ambiguous
    card = result.get("confirmCard")
    if isinstance(card, dict):
        card["warnings"] = list(catalog_warnings) + list(card.get("warnings") or [])
    return result


def _feature_base(token: str) -> str:
    return str(token).split(":", 1)[0]


def _feature_bases(features: Any) -> set[str]:
    if not isinstance(features, list):
        return set()
    return {_feature_base(f) for f in features if isinstance(f, str) and f.strip()}


def _by_feature_entry(by_feature: dict, base_name: str) -> dict | None:
    """Look up settings-map byFeature with case-insensitive feature base."""
    if not isinstance(by_feature, dict) or not base_name:
        return None
    entry = by_feature.get(base_name)
    if isinstance(entry, dict):
        return entry
    lower = base_name.lower()
    for key, val in by_feature.items():
        if isinstance(key, str) and key.lower() == lower and isinstance(val, dict):
            return val
    return None


def required_setting_paths_for_features(
    features: list[str], settings_map: dict
) -> set[str]:
    """Normalized setting paths required by the given feature tokens."""
    by_feature = settings_map.get("byFeature") or {}
    paths: set[str] = set()
    for feat in features:
        if not isinstance(feat, str) or not feat.strip():
            continue
        entry = _by_feature_entry(by_feature, _feature_base(feat))
        if not entry:
            continue
        for req in entry.get("required") or []:
            path = req.get("path") if isinstance(req, dict) else None
            if isinstance(path, str) and path.strip():
                paths.add(normalize_settings_path(path))
    return paths


def _tokens_by_base(features: list[str]) -> dict[str, set[str]]:
    """Group feature tokens by case-insensitive base name.

    The dict key is a display base (first-seen casing). Values keep the
    on-disk tokens so quantity diffs still show the real strings.
    """
    by_base: dict[str, set[str]] = {}
    lower_to_key: dict[str, str] = {}
    for feat in features:
        base = _feature_base(feat)
        key = lower_to_key.setdefault(base.lower(), base)
        by_base.setdefault(key, set()).add(feat)
    return by_base


def _norm_feature_token(token: str) -> str:
    """Case-fold the feature base; keep quantity suffix as-is."""
    if ":" not in token:
        return token.lower()
    base, qty = token.split(":", 1)
    return f"{base.lower()}:{qty}"


# Top-level keys owned by dedicated delta ops (not delta.set / delta.unset).
_DELTA_RESERVED_TOP = frozenset(
    {"features", "settings", "objectSettings", "edition"}
)
DELTA_KEYS = frozenset(
    {
        "addFeatures",
        "removeFeatures",
        "setEdition",
        "set",
        "unset",
        "setSettings",
        "unsetSettings",
        "setObjectSettings",
        "unsetObjectSettings",
    }
)
_DIFF_SPECIAL_TOP = frozenset(
    {"features", "settings", "objectSettings", "edition"}
)


def diff_scratch_defs(
    before: dict, after: dict, settings_map: dict | None = None
) -> dict:
    """Whole-file before→after delta for refine Preview cards.

    Compares the base document as loaded (copy-through) to the post-delta
    document. Feature add/remove use base names (``Feature:N`` → ``Feature``);
    quantity-only edits surface in ``featuresQuantityChanged``. Top-level
    scalars and ``objectSettings`` are included so unrelated fields never
    silently disappear from the card.
    """
    before = before if isinstance(before, dict) else {}
    after = after if isinstance(after, dict) else {}
    before_feats = [
        f for f in (before.get("features") or []) if isinstance(f, str) and f.strip()
    ]
    after_feats = [
        f for f in (after.get("features") or []) if isinstance(f, str) and f.strip()
    ]
    # Case-insensitive bases: re-adding Communities over hand-written
    # "communities" must not show as both added and removed.
    before_by_base = _tokens_by_base(before_feats)
    after_by_base = _tokens_by_base(after_feats)
    before_lower = {b.lower(): b for b in before_by_base}
    after_lower = {b.lower(): b for b in after_by_base}
    features_added = sorted(
        after_lower[k] for k in after_lower.keys() - before_lower.keys()
    )
    features_removed = sorted(
        before_lower[k] for k in before_lower.keys() - after_lower.keys()
    )

    features_quantity_changed: list[dict[str, Any]] = []
    for base_lower in sorted(before_lower.keys() & after_lower.keys()):
        before_key = before_lower[base_lower]
        after_key = after_lower[base_lower]
        before_tokens = before_by_base.get(before_key) or set()
        after_tokens = after_by_base.get(after_key) or set()
        before_norm = {_norm_feature_token(t) for t in before_tokens}
        after_norm = {_norm_feature_token(t) for t in after_tokens}
        if before_norm != after_norm:
            features_quantity_changed.append(
                {
                    "base": after_key,
                    "before": sorted(before_tokens),
                    "after": sorted(after_tokens),
                }
            )

    before_settings = (
        before.get("settings") if isinstance(before.get("settings"), dict) else {}
    )
    after_settings = (
        after.get("settings") if isinstance(after.get("settings"), dict) else {}
    )
    before_flat = dict(_flatten(before_settings))
    after_flat = dict(_flatten(after_settings))
    settings_added = sorted(p for p in after_flat if p not in before_flat)
    settings_removed = sorted(p for p in before_flat if p not in after_flat)
    settings_changed = sorted(
        p
        for p in before_flat
        if p in after_flat and before_flat[p] != after_flat[p]
    )

    orphaned: list[str] = []
    if settings_map is not None and features_removed:
        removed_required = required_setting_paths_for_features(
            features_removed, settings_map
        )
        still_required = required_setting_paths_for_features(
            after_feats, settings_map
        )
        # Report the on-disk path (UpperCamel preserved) so unsetSettings works.
        orphaned = sorted(
            {
                disk
                for p in removed_required
                if p not in still_required
                for disk in [on_disk_settings_path(before_settings, p)]
                if disk is not None
            }
        )

    before_keys = {k for k in before if k not in _DIFF_SPECIAL_TOP}
    after_keys = {k for k in after if k not in _DIFF_SPECIAL_TOP}
    fields_added = sorted(after_keys - before_keys)
    fields_removed = sorted(before_keys - after_keys)
    fields_changed = sorted(
        k
        for k in before_keys & after_keys
        if before.get(k) != after.get(k)
    )

    before_obj = (
        before.get("objectSettings")
        if isinstance(before.get("objectSettings"), dict)
        else {}
    )
    after_obj = (
        after.get("objectSettings")
        if isinstance(after.get("objectSettings"), dict)
        else {}
    )
    before_obj_keys = set(before_obj)
    after_obj_keys = set(after_obj)
    object_settings_added = sorted(after_obj_keys - before_obj_keys)
    object_settings_removed = sorted(before_obj_keys - after_obj_keys)
    object_settings_changed = sorted(
        k
        for k in before_obj_keys & after_obj_keys
        if before_obj.get(k) != after_obj.get(k)
    )

    edition_before = before.get("edition")
    edition_after = after.get("edition")
    return {
        "featuresAdded": features_added,
        "featuresRemoved": features_removed,
        "featuresQuantityChanged": features_quantity_changed,
        "editionBefore": edition_before,
        "editionAfter": edition_after,
        "editionChanged": edition_before != edition_after,
        "settingsAdded": settings_added,
        "settingsRemoved": settings_removed,
        "settingsChanged": settings_changed,
        "settingsOrphanedByRemovedFeatures": orphaned,
        "fieldsAdded": fields_added,
        "fieldsRemoved": fields_removed,
        "fieldsChanged": fields_changed,
        "objectSettingsAdded": object_settings_added,
        "objectSettingsRemoved": object_settings_removed,
        "objectSettingsChanged": object_settings_changed,
    }


def _has_refine_intent(delta: dict) -> bool:
    if delta.get("addFeatures") or delta.get("removeFeatures"):
        return True
    if "setEdition" in delta:
        return True
    if delta.get("set") or delta.get("unset"):
        return True
    if delta.get("setSettings") or delta.get("unsetSettings"):
        return True
    if delta.get("setObjectSettings") or delta.get("unsetObjectSettings"):
        return True
    return False


def _result_envelope(
    *,
    ok: bool,
    document: dict,
    errors: list[str],
    warnings: list[str],
    org_name_suggestions: list[str] | None = None,
) -> dict:
    suggested_path = suggest_purpose_path(document)
    settings_for_card = (
        document.get("settings") if isinstance(document.get("settings"), dict) else {}
    )
    return {
        "ok": ok,
        "document": document,
        "errors": errors,
        "warnings": warnings,
        "suggestedPath": suggested_path,
        "confirmCard": {
            "edition": document.get("edition"),
            "features": document.get("features") or [],
            "settingsPaths": sorted(p for p, _ in _flatten(settings_for_card)),
            "orgName": document.get("orgName"),
            "orgNameSuggestions": org_name_suggestions or [],
            "sourceOrg": document.get("sourceOrg"),
            "snapshot": document.get("snapshot"),
            "suggestedPath": suggested_path,
            "warnings": warnings,
            "errors": errors,
        },
    }


def apply_refine_delta(
    base_doc: dict, delta: dict, features_doc: dict, settings_map: dict
) -> dict:
    """Copy-through base, apply structured delta; catalog only newly added tokens.

    Existing features/settings/objectSettings/top-level fields are preserved
    verbatim unless the delta names them. Catalog mapping + required-settings
    enrichment run only for ``addFeatures`` (and their dependsOn siblings).
    """
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(base_doc, dict):
        errors.append(
            f"base scratch-def must be a JSON object (got {type(base_doc).__name__})"
        )
        return _result_envelope(
            ok=False, document={}, errors=errors, warnings=warnings
        )
    if not isinstance(delta, dict):
        errors.append(
            f"refine delta must be a JSON object (got {type(delta).__name__})"
        )
        return _result_envelope(
            ok=False, document=deepcopy(base_doc), errors=errors, warnings=warnings
        )
    unknown = sorted(set(delta) - DELTA_KEYS)
    if unknown:
        errors.append(f"unknown refine delta keys: {', '.join(unknown)}")
    if not _has_refine_intent(delta):
        errors.append(
            "underspecified refine delta — provide addFeatures, removeFeatures, "
            "setEdition, set/unset, setSettings/unsetSettings, or "
            "setObjectSettings/unsetObjectSettings"
        )

    out = deepcopy(base_doc)

    if "setEdition" in delta:
        edition = delta["setEdition"]
        if edition in (None, ""):
            errors.append("setEdition must be a non-empty edition string")
        elif _illegal_edition(edition, catalog_editions(features_doc)):
            errors.append(_illegal_edition(edition, catalog_editions(features_doc)))
        else:
            out["edition"] = edition

    set_block = delta.get("set")
    if set_block is not None:
        if not isinstance(set_block, dict):
            errors.append(
                f"delta.set must be a JSON object (got {type(set_block).__name__})"
            )
        else:
            for key, val in set_block.items():
                if key in _DELTA_RESERVED_TOP:
                    errors.append(
                        f"delta.set cannot include '{key}' — use dedicated delta keys"
                    )
                    continue
                out[key] = deepcopy(val)

    unset_block = delta.get("unset")
    if unset_block is not None:
        if not isinstance(unset_block, list):
            errors.append(
                f"delta.unset must be a list of keys (got {type(unset_block).__name__})"
            )
        else:
            for key in unset_block:
                if not isinstance(key, str) or not key.strip():
                    warnings.append(f"delta.unset skipped non-string key {key!r}")
                    continue
                if key in _DELTA_RESERVED_TOP:
                    errors.append(
                        f"delta.unset cannot include '{key}' — use dedicated delta keys"
                    )
                    continue
                out.pop(key, None)

    feats: list[str] = []
    for raw in out.get("features") or []:
        if isinstance(raw, str) and raw.strip():
            feats.append(raw)
        else:
            warnings.append(f"non-string feature {raw!r} in base — dropped")

    remove_raw = delta.get("removeFeatures")
    remove_bases_lower: set[str] = set()
    if remove_raw is not None:
        if not isinstance(remove_raw, list):
            errors.append(
                "delta.removeFeatures must be a list "
                f"(got {type(remove_raw).__name__})"
            )
        else:
            for raw in remove_raw:
                if not isinstance(raw, str) or not raw.strip():
                    warnings.append(
                        f"non-string removeFeatures entry {raw!r} — skipped"
                    )
                    continue
                remove_bases_lower.add(_feature_base(raw.strip()).lower())
    present_bases = {_feature_base(f).lower() for f in feats}
    for missing in sorted(remove_bases_lower - present_bases):
        warnings.append(f"removeFeatures: '{missing}' not present in base — no change")
    if remove_bases_lower:
        feats = [
            f for f in feats if _feature_base(f).lower() not in remove_bases_lower
        ]

    newly_added: list[str] = []
    add_raw = delta.get("addFeatures")
    if add_raw is not None:
        if not isinstance(add_raw, list):
            errors.append(
                f"delta.addFeatures must be a list (got {type(add_raw).__name__})"
            )
        else:
            for raw in add_raw:
                if not isinstance(raw, str):
                    warnings.append(f"non-string feature {raw!r} — dropped")
                    continue
                tokens, w = expand_feature_tokens(raw, features_doc)
                warnings.extend(w)
                for mapped in tokens:
                    base_lower = _feature_base(mapped).lower()
                    at = next(
                        (
                            i
                            for i, f in enumerate(feats)
                            if _feature_base(f).lower() == base_lower
                        ),
                        None,
                    )
                    if at is None:
                        feats.append(mapped)
                    else:
                        # Replace in place so a quantity change keeps list order.
                        feats[at] = mapped
                        feats = [
                            f
                            for i, f in enumerate(feats)
                            if i == at or _feature_base(f).lower() != base_lower
                        ]
                    newly_added.append(mapped)
    if newly_added:
        expanded, dep_w = enrich_feature_dependencies(newly_added, features_doc)
        warnings.extend(dep_w)
        present = {_feature_base(f).lower() for f in feats}
        for dep in expanded:
            dep_base = _feature_base(dep).lower()
            if dep_base in present:
                continue
            feats.append(dep)
            present.add(dep_base)
            newly_added.append(dep)

    if "features" in out or feats:
        out["features"] = feats

    _warn_edition_and_entitlement(feats, out, features_doc, warnings)

    settings = (
        deepcopy(out["settings"])
        if isinstance(out.get("settings"), dict)
        else {}
    )
    set_settings = delta.get("setSettings")
    if set_settings is not None:
        if not isinstance(set_settings, dict):
            errors.append(
                "delta.setSettings must be a JSON object "
                f"(got {type(set_settings).__name__})"
            )
        else:
            expanded, nw = expand_settings_delta(set_settings)
            warnings.extend(nw)
            merge_settings_preserving_category_case(settings, expanded)

    unset_settings = delta.get("unsetSettings")
    if unset_settings is not None:
        if not isinstance(unset_settings, list):
            errors.append(
                "delta.unsetSettings must be a list of paths "
                f"(got {type(unset_settings).__name__})"
            )
        else:
            for path in unset_settings:
                if not isinstance(path, str) or not path.strip():
                    warnings.append(
                        f"delta.unsetSettings skipped non-string path {path!r}"
                    )
                    continue
                if not delete_by_path(settings, path):
                    warnings.append(
                        f"delta.unsetSettings path not present: {path}"
                    )

    if newly_added:
        settings, ew = enrich_settings(
            newly_added,
            settings,
            settings_map,
            rewrite_existing_keys=False,
        )
        warnings.extend(ew)

    if settings:
        out["settings"] = settings
    elif "settings" in out:
        del out["settings"]

    if "setObjectSettings" in delta or "unsetObjectSettings" in delta:
        obj = (
            deepcopy(out["objectSettings"])
            if isinstance(out.get("objectSettings"), dict)
            else {}
        )
        set_obj = delta.get("setObjectSettings")
        if set_obj is not None:
            if not isinstance(set_obj, dict):
                errors.append(
                    "delta.setObjectSettings must be a JSON object "
                    f"(got {type(set_obj).__name__})"
                )
            else:
                deep_merge_dict(obj, deepcopy(set_obj))
        unset_obj = delta.get("unsetObjectSettings")
        if unset_obj is not None:
            if not isinstance(unset_obj, list):
                errors.append(
                    "delta.unsetObjectSettings must be a list "
                    f"(got {type(unset_obj).__name__})"
                )
            else:
                for key in unset_obj:
                    if not isinstance(key, str) or not key.strip():
                        warnings.append(
                            f"delta.unsetObjectSettings skipped {key!r}"
                        )
                        continue
                    obj.pop(key, None)
        if obj:
            out["objectSettings"] = obj
        elif "objectSettings" in out:
            del out["objectSettings"]

    # Untouched objectSettings is copy-through: no key rewrite, no pruning.
    if ("setObjectSettings" in delta or "unsetObjectSettings" in delta) and (
        "objectSettings" in out
    ):
        cleaned = validate_object_settings(out.get("objectSettings"), errors, warnings)
        if cleaned is None:
            del out["objectSettings"]
        else:
            out["objectSettings"] = cleaned

    # Coerce only when this delta set hasSampleData — leave base value as-is.
    if isinstance(set_block, dict) and "hasSampleData" in set_block and "hasSampleData" in out:
        coerced, w = coerce_has_sample_data(out["hasSampleData"])
        out["hasSampleData"] = coerced
        warnings.extend(w)

    # orgName rewrite + My Domain suggestions only when this delta set orgName.
    org_name_suggestions: list[str] = []
    if isinstance(set_block, dict) and "orgName" in set_block:
        org_name_suggestions = _apply_orgname_and_namespace(out, errors, warnings)

    # Semantic gates that schema does not encode — check the post-delta document
    # without rewriting unrelated base fields.
    if out.get("sourceOrg") and out.get("snapshot"):
        errors.append(
            "sourceOrg and snapshot are mutually exclusive — keep only one base"
        )
    if out.get("template"):
        errors.append(
            "template field refused — for org shape use sourceOrg (after listing "
            "via dx-org-shape-manage); for snapshot use snapshot (via "
            "dx-org-snapshot-manage). Pure shape/snapshot create: hand off those skills."
        )

    warnings.extend(_stale_base_feature_warnings(out, base_doc, features_doc))
    _schema_gate(out, errors, warnings, baseline=base_doc)
    return _result_envelope(
        ok=not _is_hard_fail(errors),
        document=out,
        errors=errors,
        warnings=warnings,
        org_name_suggestions=org_name_suggestions,
    )


def _stale_base_feature_warnings(
    out: dict, base_doc: dict, features_doc: dict
) -> list[str]:
    """Warn about kept base features the current catalog no longer lists.

    Copy-through keeps the user's untouched features verbatim, so a feature
    retired from the public catalog would otherwise survive silently and only
    fail at org creation. Warn only; never remove without the user's say.
    """
    known = _index_features(features_doc)
    if not known:
        return []
    kept = [
        f for f in _feature_bases(out.get("features"))
        if f in _feature_bases(base_doc.get("features")) and f.lower() not in known
    ]
    if not kept:
        return []
    names = ", ".join(sorted(kept))
    return [
        f"not in the current public catalog (kept as-is; may fail at org "
        f"creation): {names} — ask whether to remove"
    ]


def _load_base_for_refine(
    base: Path,
) -> tuple[dict | None, Path | None, str | None, list[str]]:
    """Return (base_doc, resolved_path, sha256, errors)."""
    path_errs = assert_safe_base_path(base)
    if path_errs:
        return None, None, None, path_errs
    base_resolved = _resolve_under_cwd(base)
    base_doc, err = _load_draft(base_resolved)
    if err:
        return None, base_resolved, None, [
            f"cannot refine invalid base {base}: not valid JSON"
        ]
    try:
        sha = _file_sha256(base_resolved)
    except OSError:
        return None, base_resolved, None, [f"cannot read base {base}"]
    return base_doc, base_resolved, sha, []


def _canon_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def same_json(a: Any, b: Any) -> bool:
    """Type-sensitive JSON equality (Python ``==`` treats ``true`` and ``1`` as equal)."""
    return _canon_json(a) == _canon_json(b)


def refine_preview_token(base_sha: str, delta: Any, document: Any = None) -> str:
    """sha256 over the base file hash + canonical delta JSON + resulting document.

    Binds a write to what the user previewed. Key order and whitespace of the
    delta do not change the token, but anything that changes the produced
    document does: an added/edited delta entry, a reordering of overlapping
    settings that yields another value, or a catalog refresh that maps tokens
    differently between preview and write.
    """
    canon = _canon_json(delta)
    if document is not None:
        canon += "\n" + _canon_json(document)
    return hashlib.sha256(f"{base_sha}\n{canon}".encode("utf-8")).hexdigest()


def _attach_refine_meta(
    result: dict,
    *,
    base: Path,
    base_doc: dict,
    base_sha: str,
    settings_map: dict,
    delta: Any = None,
) -> dict:
    """Attach whole-file diff + baseSha256 + previewToken for a refine preview/apply."""
    after_doc = result.get("document") if isinstance(result.get("document"), dict) else {}
    diff = diff_scratch_defs(base_doc, after_doc, settings_map)
    result["basePath"] = str(base)
    result["baseSha256"] = base_sha
    if result.get("ok") and same_json(after_doc, base_doc):
        result["noChanges"] = True
        result["warnings"] = list(result.get("warnings") or []) + [
            "No changes needed — the result equals the current file; nothing to write"
        ]
    token = refine_preview_token(base_sha, delta, result.get("document"))
    result["previewToken"] = token
    result["diff"] = diff
    card = result.get("confirmCard")
    if isinstance(card, dict):
        card["diff"] = diff
        card["basePath"] = str(base)
        card["baseSha256"] = base_sha
        card["previewToken"] = token
    if diff.get("settingsOrphanedByRemovedFeatures"):
        result["warnings"] = list(result.get("warnings") or []) + [
            "removed features left required settings — ask before deleting "
            + ", ".join(diff["settingsOrphanedByRemovedFeatures"])
        ]
        if isinstance(card, dict):
            card["warnings"] = list(result["warnings"])
    return result


def _run_generate_or_refine(
    *,
    file: Path | None = None,
    json_text: str | None = None,
    allow_stdin: bool = True,
    base: Path | None = None,
    dest: Path | None = None,
) -> dict:
    """Shared preview/validate body: generate (full draft) or refine (delta).

    ``dest`` (generate only) is the intended ``--out``; its current content is
    part of the preview token so a file that appears or changes afterwards
    invalidates the approval.
    """
    features_doc, settings_map, cat_w = load_runtime_catalog()
    payload, err = _resolve_draft(
        file=file, json_text=json_text, allow_stdin=allow_stdin
    )
    if err:
        return {"ok": False, "errors": [err], "warnings": cat_w}

    if base is None:
        result = _merge_catalog_warnings(
            validate_and_enrich(payload, features_doc, settings_map), cat_w
        )
        token = refine_preview_token(_dest_sha(dest), payload, result.get("document"))
        result["previewToken"] = token
        if isinstance(result.get("confirmCard"), dict):
            result["confirmCard"]["previewToken"] = token
        result["_payload"] = payload
        return result

    base_doc, _resolved, base_sha, base_errs = _load_base_for_refine(base)
    if base_errs:
        return {
            "ok": False,
            "errors": base_errs,
            "warnings": cat_w,
            "basePath": str(base),
        }
    assert base_doc is not None and base_sha is not None
    result = _merge_catalog_warnings(
        apply_refine_delta(base_doc, payload, features_doc, settings_map), cat_w
    )
    meta = _attach_refine_meta(
        result,
        base=base,
        base_doc=base_doc,
        base_sha=base_sha,
        settings_map=settings_map,
        delta=payload,
    )
    meta["_payload"] = payload
    return meta


def _pending_preview_target(base: Path | None, out: Path | None) -> Path | None:
    """Path that owns the pending-preview slot: refine ``--base``, else generate ``--out``."""
    if base is not None:
        return base
    return out


def _pending_preview_path(target: Path | None, *, create: bool = False) -> Path | None:
    """Per-target slot for the approved preview (keyed by ``--out`` / ``--base``).

    Generate and refine each get one slot per destination path — never a shared
    ``new`` bucket. None when ``target`` is missing or the project has no
    ``config/`` cache dir (nothing is stored then and apply falls back to the
    unchecked single-turn write). Only a store creates ``cache/``; load and
    clear never write to the project.
    """
    if target is None:
        return None
    if create:
        cache_dir, _ = _ensure_cache_dir()
    else:
        cache_dir = catalog_cache_dir()
        cache_dir = cache_dir.resolve() if cache_dir is not None else None
    if cache_dir is None:
        return None
    key = hashlib.sha256(str(_resolve_under_cwd(target)).encode("utf-8")).hexdigest()[:16]
    return cache_dir / f"pending-preview-{key}.json"


def _dest_sha(target: Path | None) -> str:
    """sha256 of the destination file, or "" when it does not exist."""
    if target is None:
        return ""
    try:
        resolved = _resolve_under_cwd(target)
        return _file_sha256(resolved) if resolved.is_file() else ""
    except OSError:
        return ""


def _atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    mode_from: Path | None = None,
    mode: int | None = None,
) -> str | None:
    """Write ``data`` via a unique temp file in the same dir, then ``os.replace``.

    Replacing (never truncating in place) means an existing link or a
    pre-placed file at ``path`` is swapped out, not written through, and a
    crash leaves either the old or the new file. Returns an error message, or
    None on success. ``mode_from`` copies an existing file's permissions; else ``mode`` sets them
    explicitly (e.g. 0o600 for private state); else the umask default applies.
    """
    tmp: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=path.name + ".", suffix=".tmp", dir=str(path.parent)
        )
        tmp = Path(tmp_name)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        if mode_from is not None and mode_from.is_file():
            shutil.copymode(mode_from, tmp)
        elif mode is not None:
            os.chmod(tmp, mode)
        else:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(tmp, 0o666 & ~umask)
        os.replace(tmp, path)
        return None
    except PermissionError:
        # Windows refuses to replace a file another program holds open
        return (
            f"cannot write {path.name}: the file is locked or read-only "
            "(close any editor using it and retry)"
        )
    except OSError as e:
        return f"cannot write {path.name}: {e}"
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()


def _store_pending_preview(target: Path | None, result: dict) -> list[str]:
    """Persist the exact document shown so ``--from-preview`` can write it unchanged.

    Returns errors. A preview that cannot be stored must not leave an older
    one applicable, so the old slot is dropped first and a failure to drop it
    is reported.
    """
    storing = bool(result.get("ok") and not result.get("noChanges"))
    path = _pending_preview_path(target, create=storing)
    if path is None:
        return []
    if not storing:
        # The latest preview shows nothing to write: an older stored preview
        # must not stay applicable.
        return _clear_pending_preview(target)
    document = result.get("document")
    if not isinstance(document, dict):
        return []
    rec = {
        "createdAt": time.time(),
        "baseSha256": result.get("baseSha256") or "",
        "previewToken": result.get("previewToken") or "",
        "payload": result.get("_payload"),
        "document": document,
        "destSha256": _dest_sha(target) if not result.get("baseSha256") else "",
        "diff": result.get("diff"),
        "warnings": list(result.get("warnings") or []),
        "overwritesExisting": bool(result.get("overwritesExisting")),
    }
    try:
        data = (json.dumps(rec, indent=2) + "\n").encode("utf-8")
    except (TypeError, ValueError) as e:
        return [f"cannot store the preview: {e}"] + _clear_pending_preview(target)
    err = _atomic_write_bytes(path, data, mode=0o600)
    if err is None:
        return []
    return [f"cannot store the preview ({err}); nothing was saved"] + (
        _clear_pending_preview(target)
    )


def _load_pending_preview(target: Path | None) -> dict | None:
    path = _pending_preview_path(target)
    if path is None:
        return None
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict) or "document" not in rec:
        return None
    if not isinstance(rec.get("document"), dict):
        return None
    return rec


def _clear_pending_preview(target: Path | None) -> list[str]:
    """Drop the stored preview; returns errors when it could not be removed."""
    path = _pending_preview_path(target)
    if path is None:
        return []
    try:
        path.unlink()
    except FileNotFoundError:
        return []
    except OSError as e:
        return [
            f"cannot discard the earlier stored preview ({e}); it may still be "
            "applied — delete it by hand"
        ]
    return []


def _public_result(result: dict) -> dict:
    return {k: v for k, v in result.items() if k != "_payload"}


def cmd_validate(
    file: Path | None = None,
    *,
    json_text: str | None = None,
    allow_stdin: bool = True,
    base: Path | None = None,
) -> int:
    result = _run_generate_or_refine(
        file=file, json_text=json_text, allow_stdin=allow_stdin, base=base
    )
    print(json.dumps(_public_result(result), indent=2))
    return 0 if result.get("ok") else 1


def cmd_show_stored(base: Path | None = None, out: Path | None = None) -> int:
    """Read-only: describe the stored preview for this target (never writes)."""
    target = _pending_preview_target(base, out)
    rec = _load_pending_preview(target)
    if rec is None:
        print(json.dumps({"stored": False, "target": str(target) if target else None}, indent=2))
        return 0
    refine = bool(rec.get("baseSha256"))
    if refine:
        try:
            stale = _file_sha256(_resolve_under_cwd(target)) != rec["baseSha256"]
        except OSError:
            stale = True
    else:
        stale = _dest_sha(target) != (rec.get("destSha256") or "")
    created = rec.get("createdAt")
    print(json.dumps({
        "stored": True,
        "kind": "refine" if refine else "generate",
        "target": str(target),
        "createdAt": created,
        "stale": stale,
        "overwritesExisting": bool(rec.get("overwritesExisting")),
        "previewToken": rec.get("previewToken"),
        "baseSha256": rec.get("baseSha256") or "",
        "diff": rec.get("diff"),
        "warnings": rec.get("warnings") or [],
        "document": rec.get("document"),
    }, indent=2))
    return 0


def cmd_clear_stored(base: Path | None = None, out: Path | None = None) -> int:
    """Discard the stored preview for this target (start fresh)."""
    target = _pending_preview_target(base, out)
    errs = _clear_pending_preview(target)
    print(json.dumps({
        "cleared": not errs,
        "target": str(target) if target else None,
        "errors": errs,
    }, indent=2))
    return 1 if errs else 0


def cmd_preview(
    file: Path | None = None,
    *,
    json_text: str | None = None,
    allow_stdin: bool = True,
    base: Path | None = None,
    out: Path | None = None,
) -> int:
    """Validate and remember the shown document for the user's later consent write.

    Generate previews must pass ``out`` (the intended ``--out``) so each
    destination keeps its own pending slot. Refine keys the slot by ``base``.
    """
    result = _run_generate_or_refine(
        file=file, json_text=json_text, allow_stdin=allow_stdin, base=base, dest=out
    )
    if base is None and out is not None and result.get("ok"):
        try:
            exists = _resolve_under_cwd(out).is_file()
        except OSError:
            exists = False
        clobber = assert_safe_output_path(out)
        if clobber:
            result["ok"] = False
            result["errors"] = list(result.get("errors") or []) + clobber
            result.setdefault("suggestedPath", suggest_purpose_path({}))
            result.pop("confirmCard", None)
        if exists and result.get("ok"):
            note = (
                f"{out} already exists — writing replaces it (the original is "
                "kept in .bak); consider a refine instead"
            )
            result["warnings"] = list(result.get("warnings") or []) + [note]
            result["overwritesExisting"] = True
            if isinstance(result.get("confirmCard"), dict):
                result["confirmCard"]["warnings"] = list(result["warnings"])
    store_errs = _store_pending_preview(_pending_preview_target(base, out), result)
    if store_errs:
        result["ok"] = False
        result["errors"] = list(result.get("errors") or []) + store_errs
        result.pop("confirmCard", None)
    print(json.dumps(_public_result(result), indent=2))
    return 0 if result.get("ok") else 1


def _write_result_document(
    dest: Path,
    result: dict,
    *,
    base: Path | None,
    clear_target: Path | None,
) -> int:
    """Shared disk write for apply after validation / from-preview gating."""
    path_errs = assert_safe_output_path(dest, base=base)
    if path_errs:
        result["ok"] = False
        result["errors"] = list(result.get("errors") or []) + path_errs
        result.setdefault(
            "suggestedPath", suggest_purpose_path(result.get("document") or {})
        )
        print(json.dumps(_public_result(result), indent=2))
        return 1
    if not result.get("ok"):
        print(json.dumps(_public_result(result), indent=2))
        return 1
    dest_resolved = _resolve_under_cwd(dest)
    if dest_resolved.is_symlink():
        result["ok"] = False
        result["errors"] = list(result.get("errors") or []) + [
            "output path must not be a symlink"
        ]
        print(json.dumps(_public_result(result), indent=2))
        return 1
    indent, trailing, crlf = 2, "\n", False
    if dest_resolved.is_file():
        existing, existing_err = _load_draft(dest_resolved)
        if existing_err is None and same_json(existing, result["document"]):
            result["noChanges"] = True
            result["warnings"] = list(result.get("warnings") or []) + [
                "No changes needed — file already matches; nothing written and "
                "the backup is untouched"
            ]
            _clear_pending_preview(clear_target)
            print(json.dumps(_public_result(result), indent=2))
            return 0
        bak = next_backup_path(dest_resolved)
        bak_errs = write_backup(dest_resolved, bak)
        if bak_errs:
            result["ok"] = False
            result["errors"] = list(result.get("errors") or []) + bak_errs
            print(json.dumps(_public_result(result), indent=2))
            return 1
        result["backup"] = str(Path(dest).with_name(bak.name))
        if base is not None:
            try:
                raw_text = dest_resolved.read_bytes().decode("utf-8")
                indent, trailing = json_style_of(raw_text)
                crlf = "\r\n" in raw_text
            except (OSError, UnicodeDecodeError):
                pass
    out_text = (
        json.dumps(result["document"], indent=indent, ensure_ascii=False) + trailing
    )
    if crlf:
        # dumps escapes newlines inside strings, so every "\n" here is layout
        out_text = out_text.replace("\n", "\r\n")
    write_err = _atomic_write_bytes(
        dest_resolved, out_text.encode("utf-8"), mode_from=dest_resolved
    )
    if write_err:
        result["ok"] = False
        result["errors"] = list(result.get("errors") or []) + [write_err]
        print(json.dumps(_public_result(result), indent=2))
        return 1
    result["written"] = str(dest)
    _clear_pending_preview(clear_target)
    print(json.dumps(_public_result(result), indent=2))
    return 0


def cmd_apply(
    dest: Path,
    file: Path | None = None,
    *,
    json_text: str | None = None,
    allow_stdin: bool = True,
    base: Path | None = None,
    base_sha256: str | None = None,
    preview_token: str | None = None,
    from_preview: bool = False,
) -> int:
    """Validate + write. Draft from --json / stdin / --file; only --out hits disk.

    Refine (``--base``): stdin is a structured delta (not a full rewrite).
    ``--out`` must equal ``--base``. Optional ``--base-sha256`` refuses when the
    base file changed since preview; omit it on a single-turn consent write.
    Preview stores the exact document shown, keyed per ``--out`` (generate) or
    ``--base`` (refine). ``--from-preview`` writes that stored document with no
    catalog remapping. A resent payload is written as asked and supersedes
    any stored preview; pass ``--preview-token`` (the token from the preview the
    user approved) to refuse a payload that hashes differently. Copy the prior
    file to ``.bak`` first.
    """
    target = _pending_preview_target(base, dest)
    pending = _load_pending_preview(target)
    if from_preview:
        if pending is None:
            print(json.dumps({
                "ok": False,
                "errors": ["no stored preview for this target — run preview with "
                           "the same --out/--base, show the user, then apply (or "
                           "send the payload to write it directly)"],
            }, indent=2))
            return 1
        guard_errs: list[str] = []
        if base is None and pending.get("baseSha256"):
            guard_errs.append(
                "the stored preview is a refine — pass --base (equal to --out) so "
                "the file is checked for edits since the preview"
            )
        want_token = (preview_token or "").strip().lower()
        if want_token and want_token != (pending.get("previewToken") or "").lower():
            guard_errs.append(
                "previewToken mismatch — the stored preview is not the one that "
                "was approved; re-run preview and show the new diff before writing"
            )
        want_sha = (base_sha256 or "").strip().lower()
        if want_sha and want_sha != (pending.get("baseSha256") or "").lower():
            guard_errs.append(
                "baseSha256 does not match the stored preview — re-run preview, "
                "then apply with the new baseSha256"
            )
        if base is None and not pending.get("baseSha256"):
            if _dest_sha(dest) != (pending.get("destSha256") or ""):
                guard_errs.append(
                    f"{dest} changed since the stored preview — run preview again "
                    "and show the user the new result before writing"
                )
        if guard_errs:
            print(json.dumps({"ok": False, "errors": guard_errs}, indent=2))
            return 1
        if base is not None:
            _base_doc, _resolved, base_sha, base_errs = _load_base_for_refine(base)
            if base_errs:
                print(json.dumps({
                    "ok": False,
                    "errors": base_errs,
                    "basePath": str(base),
                }, indent=2))
                return 1
            if (pending.get("baseSha256") or "") != (base_sha or ""):
                print(json.dumps({
                    "ok": False,
                    "errors": [
                        "base changed since preview — re-run preview, then apply "
                        "with the new baseSha256"
                    ],
                    "basePath": str(base),
                }, indent=2))
                return 1
        result = {
            "ok": True,
            "document": pending["document"],
            "previewToken": pending.get("previewToken") or "",
            "baseSha256": pending.get("baseSha256") or "",
        }
        if base is not None:
            result["basePath"] = str(base)
        return _write_result_document(
            dest, result, base=base, clear_target=target
        )

    result = _run_generate_or_refine(
        file=file, json_text=json_text, allow_stdin=allow_stdin, base=base, dest=dest
    )
    if base is not None:
        expected = (base_sha256 or "").strip().lower()
        if expected:
            actual = (result.get("baseSha256") or "").strip().lower()
            if not actual or expected != actual:
                result["ok"] = False
                result["errors"] = list(result.get("errors") or []) + [
                    "base changed since preview — re-run preview, then apply with "
                    "the new baseSha256"
                ]
    want = (preview_token or "").strip().lower()
    # Consent-bound generate write (--preview-token): refuse when the dest file
    # changed since the stored preview. Checked before previewToken mismatch so
    # the message matches --from-preview. A resent payload WITHOUT a token still
    # supersedes pending and writes as asked.
    if (
        want
        and pending is not None
        and not pending.get("baseSha256")
        and base is None
        and result.get("ok")
        and _dest_sha(dest) != (pending.get("destSha256") or "")
    ):
        result["ok"] = False
        result["errors"] = list(result.get("errors") or []) + [
            f"{dest} changed since the stored preview — run preview again "
            "and show the user the new result before writing"
        ]
    if want and want != (result.get("previewToken") or "").lower():
        result["ok"] = False
        result["errors"] = list(result.get("errors") or []) + [
            "previewToken mismatch — the delta, base, or destination file "
            "differs from what was previewed; re-run preview and show the new diff before "
            "writing"
        ]
    return _write_result_document(dest, result, base=base, clear_target=target)


def cmd_map(tokens: list[str]) -> int:
    features_doc, _, cat_w = load_runtime_catalog()
    mapped = []
    warnings: list[str] = list(cat_w)
    for t in tokens:
        toks, w = expand_feature_tokens(t, features_doc)
        warnings.extend(w)
        mapped.extend(toks)
    print(json.dumps({"mapped": mapped, "warnings": warnings}, indent=2))
    return 0


def _add_draft_source_args(sp: argparse.ArgumentParser) -> None:
    """Draft/delta stays in agent context: prefer --json or stdin; --file optional."""
    sp.add_argument(
        "--json",
        dest="json_text",
        default=None,
        help=(
            "Generate: full scratch-def JSON. Refine (--base): structured delta "
            "JSON (addFeatures/removeFeatures/setEdition/set/…). Keep in chat."
        ),
    )
    sp.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Optional path to a draft/delta JSON file (tests / rare); prefer --json or stdin",
    )
    sp.add_argument(
        "--base",
        type=Path,
        default=None,
        help=(
            "Existing config/*scratch-def.json to patch (refine). Stdin/json is a "
            "structured delta; helper copy-through applies it, catalogs new "
            "features only, and attaches a whole-file diff + baseSha256. "
            "Apply requires --out equal to --base."
        ),
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="Validate + enrich; print result JSON")
    _add_draft_source_args(v)

    pr = sub.add_parser(
        "preview",
        help="Same as validate (intent/edition/features/settings; no write)",
    )
    _add_draft_source_args(pr)
    pr.add_argument(
        "--out",
        type=Path,
        default=None,
        help=(
            "Generate: intended apply --out path — keys the pending-preview "
            "slot so each destination keeps its own stored document. Refine "
            "keys by --base (this flag is ignored when --base is set)."
        ),
    )

    pr.add_argument(
        "--show-stored",
        dest="show_stored",
        action="store_true",
        help="Read-only: describe the stored preview for --out/--base; no draft needed.",
    )
    pr.add_argument(
        "--clear-stored",
        dest="clear_stored",
        action="store_true",
        help="Discard the stored preview for --out/--base (start fresh).",
    )

    a = sub.add_parser("apply", help="Validate + write enriched document")
    _add_draft_source_args(a)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument(
        "--base-sha256",
        dest="base_sha256",
        default=None,
        help=(
            "Optional with --base: sha256 of the base file from preview "
            "baseSha256; when set, apply refuses if the base changed since "
            "preview. Omit on a single-turn consent write."
        ),
    )

    a.add_argument(
        "--preview-token",
        dest="preview_token",
        default=None,
        help=(
            "Optional with --base: previewToken from the preview the user "
            "approved; apply refuses when this delta/base hashes differently."
        ),
    )

    a.add_argument(
        "--from-preview",
        dest="from_preview",
        action="store_true",
        help=(
            "Write the payload stored by the last preview for this target "
            "(no stdin/--json). Refuses when none is stored or the base changed."
        ),
    )

    m = sub.add_parser("map", help="Map raw feature tokens via cache")
    m.add_argument("tokens", nargs="+")

    args = p.parse_args(argv)
    if args.cmd == "validate":
        return cmd_validate(
            file=args.file, json_text=args.json_text, base=args.base
        )
    if args.cmd == "preview" and args.show_stored:
        return cmd_show_stored(base=args.base, out=args.out)
    if args.cmd == "preview" and args.clear_stored:
        return cmd_clear_stored(base=args.base, out=args.out)
    if args.cmd == "preview":
        return cmd_preview(
            file=args.file,
            json_text=args.json_text,
            base=args.base,
            out=args.out,
        )
    if args.cmd == "apply":
        return cmd_apply(
            args.out,
            file=args.file,
            json_text=args.json_text,
            base=args.base,
            base_sha256=args.base_sha256,
            preview_token=args.preview_token,
            from_preview=args.from_preview,
        )
    if args.cmd == "map":
        return cmd_map(args.tokens)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
