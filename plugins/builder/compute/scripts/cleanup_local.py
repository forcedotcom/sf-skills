#!/usr/bin/env python3
"""Remove local source files for a compute app after teardown.

Deletes:
  - force-app/main/default/computeApps/<Name>/
  - force-app/main/default/externalClientApps/<Name>.eca-meta.xml
  - force-app/main/default/extlClntAppGlobalOauthSets/<Name>.ecaGlblOauth-meta.xml
  - force-app/main/default/extlClntAppOauthSettings/<Name>_oauth.ecaOauth-meta.xml
  - force-app/main/default/extlClntAppOauthPolicies/<Name>_oauthPlcy.ecaOauthPlcy-meta.xml

Each path is removed only if it exists. Reports what was removed, what was
already absent, and what failed (permission errors, etc.).

Exits 0 when all found paths were removed successfully, 1 if any removal failed.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from _utils import validate_name


def _remove(path: Path) -> dict:
    """Remove a file or directory tree. Returns {ok, skipped, path, error}."""
    if not path.exists():
        return {"ok": True, "skipped": True, "path": str(path), "error": None}
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        return {"ok": True, "skipped": False, "path": str(path), "error": None}
    except OSError as exc:
        return {"ok": False, "skipped": False, "path": str(path),
                "error": f"Failed to remove {path}: {exc}"}


def cleanup_local(name: str, project_dir: Path) -> dict:
    """Remove all local source for a compute app. Returns {ok, removed, skipped, failed}."""
    name_err = validate_name(name)
    if name_err:
        return {"ok": False, "removed": [], "skipped": [], "failed": [],
                "error": name_err}

    base = project_dir / "force-app" / "main" / "default"
    base_resolved = base.resolve()

    targets = [
        base / "computeApps" / name,
        base / "externalClientApps" / f"{name}.eca-meta.xml",
        base / "extlClntAppGlobalOauthSets" / f"{name}.ecaGlblOauth-meta.xml",
        base / "extlClntAppOauthSettings" / f"{name}_oauth.ecaOauth-meta.xml",
        base / "extlClntAppOauthPolicies" / f"{name}_oauthPlcy.ecaOauthPlcy-meta.xml",
    ]

    removed, skipped, failed = [], [], []

    for target in targets:
        try:
            if not target.resolve().is_relative_to(base_resolved):
                return {"ok": False, "removed": removed, "skipped": skipped,
                        "failed": failed,
                        "error": f"Unsafe path '{target}' escapes project directory"}
        except ValueError:
            return {"ok": False, "removed": removed, "skipped": skipped,
                    "failed": failed,
                    "error": f"Unsafe path '{target}' escapes project directory"}
        r = _remove(target)
        if r["skipped"]:
            skipped.append(r["path"])
            print(f"    ↳ skipped (not found): {target}", file=sys.stderr)
        elif r["ok"]:
            removed.append(r["path"])
            print(f"    ↳ removed: {target}", file=sys.stderr)
        else:
            failed.append({"path": r["path"], "error": r["error"]})
            print(f"    ↳ FAILED: {r['error']}", file=sys.stderr)

    ok = len(failed) == 0
    return {
        "ok": ok,
        "removed": removed,
        "skipped": skipped,
        "failed": failed,
        "error": failed[0]["error"] if failed else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Remove local source files for a compute app."
    )
    parser.add_argument("--name", required=True, help="Compute app name (e.g. DealScorer2)")
    parser.add_argument("--project-dir", default=".",
                        help="Salesforce DX project root (default: current directory)")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    if not project_dir.is_dir():
        result = {"ok": False, "error": f"Project directory not found: {project_dir}",
                  "removed": [], "skipped": [], "failed": []}
        if args.json_output:
            print(json.dumps(result))
        return 1

    print(f"  Cleaning local source for '{args.name}' in {project_dir}…", file=sys.stderr)
    result = cleanup_local(args.name, project_dir)

    if args.json_output:
        print(json.dumps(result))

    if result["ok"]:
        print(f"\n✓ Local source cleaned ({len(result['removed'])} removed, "
              f"{len(result['skipped'])} already absent)", file=sys.stderr)
        return 0
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
