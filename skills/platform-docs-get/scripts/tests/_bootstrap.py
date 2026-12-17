"""Shared sys.path bootstrap for the platform-docs-get script tests."""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent

s = str(_SCRIPTS_DIR)
if s not in sys.path:
    sys.path.insert(0, s)
