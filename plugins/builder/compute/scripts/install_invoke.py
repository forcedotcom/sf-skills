#!/usr/bin/env python3
"""Install the bundled local-invocation script into a compute app.

Copies this plugin's skills/compute-develop/assets/invoke.sh to <app-dir>/bin/invoke.sh
(executable) when the app doesn't have one, and removes the legacy bin/invoke.py if it is
there. compute-develop runs this after scaffolding, and again for apps that never went
through the scaffold: hand-scaffolded languages, recovered services, apps pulled by
compute-retrieve, and apps created before the script shipped.

An existing bin/invoke.sh is left alone unless --force is given.

Exits 0 on success, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ASSET = Path(__file__).resolve().parent.parent / "skills" / "compute-develop" / "assets" / "invoke.sh"


def install(app_dir: Path, force: bool = False) -> dict:
    """Install invoke.sh into app_dir/bin. Returns {ok, installed, removed_legacy, path, error}."""
    result: dict = {"ok": False, "installed": False, "removed_legacy": False,
                    "path": None, "error": None}
    if not app_dir.is_dir():
        result["error"] = (f"App directory not found: {app_dir.resolve()}. A relative --app-dir is "
                           "resolved against the current directory.")
        return result
    if not ASSET.is_file():
        result["error"] = f"The bundled invoke.sh is missing from the plugin ({ASSET})."
        return result

    app_root = app_dir.resolve()
    bin_dir = app_dir / "bin"
    target = bin_dir / "invoke.sh"
    legacy = bin_dir / "invoke.py"
    for path in (bin_dir, target, legacy):
        if not path.resolve().is_relative_to(app_root):
            result["error"] = f"'{path}' resolves outside the app directory; refusing to touch it."
            return result
    result["path"] = str(target)

    try:
        if legacy.is_symlink() or legacy.is_file():
            legacy.unlink()
            result["removed_legacy"] = True
        if force or not target.exists():
            bin_dir.mkdir(exist_ok=True)
            if target.is_symlink():
                target.unlink()
            shutil.copyfile(ASSET, target)
            target.chmod(0o755)
            result["installed"] = True
        elif not target.is_file():
            result["error"] = f"'{target}' exists and isn't a file."
            return result
    except OSError as exc:
        result["error"] = f"Could not install invoke.sh: {exc}"
        return result
    result["ok"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Install bin/invoke.sh into a compute app.")
    parser.add_argument("--app-dir", default=".", help="The compute app's directory (default: cwd)")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing bin/invoke.sh")
    parser.add_argument("--json", dest="json_output", action="store_true")
    args = parser.parse_args()

    result = install(Path(args.app_dir), args.force)
    if result["ok"]:
        what = "installed" if result["installed"] else "already present"
        print(f"✓ bin/invoke.sh {what}" + ("; removed legacy bin/invoke.py" if result["removed_legacy"] else ""),
              file=sys.stderr)
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if args.json_output:
        print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
