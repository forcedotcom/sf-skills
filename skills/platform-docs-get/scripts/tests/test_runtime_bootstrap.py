"""Regression tests for the isolated runtime re-exec decision.

The runtime venv's ``bin/python`` is a symlink chain into the interpreter that
created it. Comparing resolved executable paths therefore also matches an
invocation of that base interpreter, which has no Playwright installed and
skips the re-exec that installs it.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import _bootstrap  # noqa: F401

import runtime_bootstrap as rb


class MaybeReexecTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        for key in ("SF_DOCS_RUNTIME_ACTIVE", "SF_DOCS_RUNTIME_ROOT", "PLAYWRIGHT_BROWSERS_PATH"):
            os.environ.pop(key, None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)

    def test_shared_base_interpreter_reexecs_into_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "base"
            base.mkdir()
            base_python = base / "python3"
            base_python.touch()
            venv = root / "runtime" / "venv"
            bin_dir = venv / "bin"
            bin_dir.mkdir(parents=True)
            runtime_python = bin_dir / "python"
            try:
                runtime_python.symlink_to(base_python)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are unavailable on this platform")

            execve = mock.Mock()
            with mock.patch.object(rb, "sf_docs_runtime_root", return_value=venv.parent), \
                 mock.patch.object(rb, "sf_docs_runtime_python", return_value=runtime_python), \
                 mock.patch.object(sys, "executable", str(base_python)), \
                 mock.patch.object(sys, "prefix", str(base)), \
                 mock.patch.object(rb.os, "execve", execve):
                reexeced = rb.maybe_reexec_in_sf_docs_runtime(str(root / "script.py"))

            self.assertTrue(reexeced)
            execve.assert_called_once()
            args = execve.call_args[0]
            self.assertEqual(args[0], str(runtime_python))
            self.assertEqual(args[1][0], str(runtime_python))
            self.assertEqual(args[2]["SF_DOCS_RUNTIME_ACTIVE"], "1")
            self.assertEqual(args[2]["SF_DOCS_RUNTIME_ROOT"], str(venv.parent))

    def test_interpreter_inside_runtime_venv_does_not_reexec(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            venv = root / "runtime" / "venv"
            bin_dir = venv / "bin"
            bin_dir.mkdir(parents=True)
            runtime_python = bin_dir / "python"
            runtime_python.touch()

            execve = mock.Mock()
            with mock.patch.object(rb, "sf_docs_runtime_root", return_value=venv.parent), \
                 mock.patch.object(rb, "sf_docs_runtime_python", return_value=runtime_python), \
                 mock.patch.object(sys, "executable", str(runtime_python)), \
                 mock.patch.object(sys, "prefix", str(venv)), \
                 mock.patch.object(rb.os, "execve", execve):
                reexeced = rb.maybe_reexec_in_sf_docs_runtime(str(root / "script.py"))

            self.assertFalse(reexeced)
            execve.assert_not_called()
            self.assertEqual(os.environ["SF_DOCS_RUNTIME_ACTIVE"], "1")

    def test_windows_scripts_layout_inside_venv_does_not_reexec(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            venv = root / "runtime" / "venv"
            scripts_dir = venv / "Scripts"
            scripts_dir.mkdir(parents=True)
            runtime_python = scripts_dir / "python.exe"
            runtime_python.touch()

            execve = mock.Mock()
            with mock.patch.object(rb, "sf_docs_runtime_root", return_value=venv.parent), \
                 mock.patch.object(rb, "sf_docs_runtime_python", return_value=runtime_python), \
                 mock.patch.object(sys, "executable", str(runtime_python)), \
                 mock.patch.object(sys, "prefix", str(venv)), \
                 mock.patch.object(rb.os, "execve", execve):
                reexeced = rb.maybe_reexec_in_sf_docs_runtime(str(root / "script.py"))

            self.assertFalse(reexeced)
            execve.assert_not_called()

    def test_missing_runtime_python_does_not_reexec(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = root / "runtime" / "venv" / "bin" / "python"
            execve = mock.Mock()
            with mock.patch.object(rb, "sf_docs_runtime_root", return_value=root / "runtime"), \
                 mock.patch.object(rb, "sf_docs_runtime_python", return_value=missing), \
                 mock.patch.object(rb.os, "execve", execve):
                reexeced = rb.maybe_reexec_in_sf_docs_runtime(str(root / "script.py"))

            self.assertFalse(reexeced)
            execve.assert_not_called()

    def test_active_guard_short_circuits(self):
        os.environ["SF_DOCS_RUNTIME_ACTIVE"] = "1"
        execve = mock.Mock()
        with mock.patch.object(rb.os, "execve", execve):
            reexeced = rb.maybe_reexec_in_sf_docs_runtime("script.py")
        self.assertFalse(reexeced)
        execve.assert_not_called()


if __name__ == "__main__":
    unittest.main()
