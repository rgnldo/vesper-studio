"""Ambiente de processos filhos a partir do AppImage (PyInstaller)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import child_env
import server


class ChildEnvTests(unittest.TestCase):
    def test_outside_frozen_environment_is_unchanged(self):
        with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/usr/lib/foo"}, clear=True), \
             patch.object(sys, "frozen", False, create=True):
            env = child_env.external_env()
        self.assertEqual(env.get("LD_LIBRARY_PATH"), "/usr/lib/foo")
        self.assertNotIn("LD_LIBRARY_PATH_ORIG", env)

    def test_restores_original_ld_library_path_from_pyinstaller(self):
        with patch.dict(os.environ, {
            "LD_LIBRARY_PATH": "/tmp/app/_internal:/tmp/app",
            "LD_LIBRARY_PATH_ORIG": "/custom/lib",
        }, clear=True):
            env = child_env.external_env()
        self.assertEqual(env.get("LD_LIBRARY_PATH"), "/custom/lib")
        self.assertNotIn("LD_LIBRARY_PATH_ORIG", env)

    def test_empty_original_removes_injected_path(self):
        with patch.dict(os.environ, {
            "LD_LIBRARY_PATH": "/tmp/app/_internal",
            "LD_LIBRARY_PATH_ORIG": "",
        }, clear=True):
            env = child_env.external_env()
        self.assertNotIn("LD_LIBRARY_PATH", env)

    def test_frozen_without_orig_filters_meipass_only(self):
        with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/tmp/app/_internal:/opt/nvidia"}, clear=True), \
             patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "_MEIPASS", "/tmp/app/_internal", create=True):
            env = child_env.external_env()
        self.assertEqual(env.get("LD_LIBRARY_PATH"), "/opt/nvidia")

    def test_run_cmd_uses_clean_environment(self):
        completed = subprocess.CompletedProcess(
            ["gnome-shell", "--version"], 0, "GNOME Shell 51.2\n", ""
        )
        with patch.dict(os.environ, {
            "LD_LIBRARY_PATH": "/tmp/app/_internal",
            "LD_LIBRARY_PATH_ORIG": "",
        }, clear=True), patch.object(server.subprocess, "run", return_value=completed) as run:
            server.run_cmd(["gnome-shell", "--version"])
        self.assertNotIn("LD_LIBRARY_PATH", run.call_args.kwargs["env"])
        self.assertNotIn("LD_LIBRARY_PATH_ORIG", run.call_args.kwargs["env"])


if __name__ == "__main__":
    unittest.main()
