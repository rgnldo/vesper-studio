"""Regressão: Instalar deve aceitar o primeiro AppImage sem exigir atualização."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import tweaks


class TweaksInstallTests(unittest.TestCase):
    def test_first_install_reaches_build(self):
        status = {"installed": False, "installed_version": "", "latest_version": "49.0-1", "update_available": False}
        with patch.object(tweaks, "tweaks_status", return_value=status):
            with patch.object(tweaks, "_tweaks_latest_deb", side_effect=RuntimeError("build reached")):
                with self.assertRaisesRegex(RuntimeError, "build reached"):
                    tweaks.tweaks_update({"force": False})

    def test_installed_current_version_does_not_rebuild(self):
        status = {"installed": True, "installed_version": "49.0-1", "latest_version": "49.0-1", "update_available": False}
        with patch.object(tweaks, "tweaks_status", return_value=status):
            with patch.object(tweaks, "_tweaks_latest_deb", side_effect=AssertionError("unexpected download")):
                result = tweaks.tweaks_update({"force": False})
        self.assertIn("já está atualizado", result["message"])


if __name__ == "__main__":
    unittest.main()
