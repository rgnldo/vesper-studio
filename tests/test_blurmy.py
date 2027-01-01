"""Blur my Shell embutido: clone + preset, sem tocar no sistema real."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class BlurMyTests(unittest.TestCase):
    def test_toggle_preserves_install_and_preset(self):
        with patch.object(server, "run_cmd", return_value=Mock(returncode=0, stdout="")) as cmd, \
             patch.object(server, "build_state", return_value={"blurmy": {"enabled": False}}), \
             patch.object(server, "blurmy_install_extension") as install, \
             patch.object(server, "blurmy_apply_preset") as preset:
            server.blurmy_configure({"enabled": False})
            cmd.assert_any_call(["gnome-extensions", "disable", server.BLURMY_UUID])
            install.assert_not_called()
            preset.assert_not_called()

    def test_area_validation_and_schema(self):
        with patch.object(server, "run_cmd") as cmd, \
             patch.object(server, "build_state", return_value={"blurmy": {"areas": {"panel": True}}}):
            for payload in ({"panel": 1}, {"invalid": True}, {"panel": True, "popup": False}, {}):
                with self.assertRaises(server.AppError):
                    server.blurmy_configure(payload)
            cmd.assert_not_called()
            server.blurmy_configure({"panel": True})
            self.assertEqual(cmd.call_args.args[0][-4:], ["set", server.BLUR_SCHEMA + ".panel", "blur", "true"])
            with patch.object(server, "DRY_RUN", True):
                self.assertTrue(server.dry_run_blocks(cmd.call_args.args[0]))

    def _bundle(self, root: Path) -> Path:
        bundle = root / "bundle"
        (bundle / server.BLURMY_UUID).mkdir(parents=True)
        (bundle / server.BLURMY_UUID / "metadata.json").write_text(
            json.dumps({"uuid": server.BLURMY_UUID}), encoding="utf-8"
        )
        (bundle / server.BLURMY_UUID / "extension.js").write_text(
            "// clone", encoding="utf-8"
        )
        (bundle / "preset.dconf").write_text(
            "[/]\nsettings-version=10\n\n[panel]\noverride-background=true\n",
            encoding="utf-8",
        )
        return bundle

    def test_bundled_clone_and_preset_exist(self):
        self.assertTrue(server.blurmy_bundled())
        metadata = json.loads(
            (server.BLURMY_BUNDLE_DIR / "metadata.json").read_text(encoding="utf-8")
        )
        self.assertEqual(metadata["uuid"], server.BLURMY_UUID)
        self.assertEqual(server.BLURMY_UUID, "blur-my-shell@aunetx")
        self.assertTrue(server.BLURMY_PRESET.is_file())
        preset = server.BLURMY_PRESET.read_text(encoding="utf-8")
        self.assertIn("[panel]", preset)
        self.assertIn("override-background=true", preset)
        self.assertIn("[overview]", preset)

    def test_install_copies_clone_and_seeds_preset_only_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = self._bundle(root)
            target = root / "user-ext" / server.BLURMY_UUID
            preset_calls = Mock(return_value=True)
            patches = (
                patch.object(server, "DRY_RUN", False),
                patch.object(server, "BLURMY_BUNDLE_ROOT", bundle),
                patch.object(server, "BLURMY_BUNDLE_DIR", bundle / server.BLURMY_UUID),
                patch.object(server, "BLURMY_PRESET", bundle / "preset.dconf"),
                patch.object(server, "BLURMY_DIR", target),
                patch.object(server, "blurmy_apply_preset", preset_calls),
            )
            for p in patches:
                p.start()
                self.addCleanup(p.stop)
            with patch.object(server, "blurmy_settings_present", return_value=False):
                info = server.blurmy_install_extension(seed_preset=True)
                self.assertTrue(info["installed"])
                self.assertTrue(info["seeded"])
                self.assertTrue((target / "metadata.json").is_file())
                self.assertTrue((target / "extension.js").is_file())
                preset_calls.assert_called_once()
            preset_calls.reset_mock()
            with patch.object(server, "blurmy_settings_present", return_value=True):
                info = server.blurmy_install_extension(seed_preset=True)
                self.assertTrue(info["installed"])
                self.assertFalse(info["seeded"])
                preset_calls.assert_not_called()

    def test_dry_run_and_missing_bundle_do_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(server, "BLURMY_BUNDLE_DIR", Path(tmp) / "nao-existe"):
            self.assertFalse(server.blurmy_bundled())
            self.assertEqual(
                server.blurmy_install_extension(), {"installed": False, "seeded": False}
            )

    def test_ensure_installed_skips_when_user_copy_exists(self):
        with patch.object(server, "blurmy_bundled", return_value=True), \
             patch.object(server, "blurmy_user_installed", return_value=True), \
             patch.object(server, "blurmy_install_extension") as install:
            server.blurmy_ensure_installed()
            install.assert_not_called()
        # A cópia da distro é respeitada: nada é instalado por cima dela.
        with patch.object(server, "blurmy_bundled", return_value=True), \
             patch.object(server, "blurmy_user_installed", return_value=False), \
             patch.object(server, "blurmy_system_installed", return_value=True), \
             patch.object(server, "blurmy_install_extension") as install:
            server.blurmy_ensure_installed()
            install.assert_not_called()
        with patch.object(server, "blurmy_bundled", return_value=True), \
             patch.object(server, "blurmy_user_installed", return_value=False), \
             patch.object(server, "blurmy_system_installed", return_value=False), \
             patch.object(server, "blurmy_install_extension") as install:
            server.blurmy_ensure_installed()
            install.assert_called_once_with(seed_preset=True)

    def test_reinstall_keeps_backup_of_user_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = self._bundle(root)
            target = root / "user-ext" / server.BLURMY_UUID
            target.mkdir(parents=True)
            (target / "extension.js").write_text("// editado pelo usuário", encoding="utf-8")
            with patch.object(server, "DRY_RUN", False), \
                 patch.object(server, "BLURMY_BUNDLE_DIR", bundle / server.BLURMY_UUID), \
                 patch.object(server, "BLURMY_DIR", target), \
                 patch.object(server, "STATE_DIR", root / "state"):
                info = server.blurmy_install_extension(seed_preset=False)
            self.assertTrue(info["installed"])
            self.assertEqual((target / "extension.js").read_text(encoding="utf-8"), "// clone")
            backup = root / "state/backups/dirs" / f"extension-{server.BLURMY_UUID}" / "extension.js"
            self.assertEqual(backup.read_text(encoding="utf-8"), "// editado pelo usuário")
            self.assertEqual(sorted(p.name for p in target.parent.iterdir()), [server.BLURMY_UUID])

    def test_state_without_gnome_tools_does_not_crash(self):
        with patch.object(server, "blurmy_bundled", return_value=True), \
             patch.object(server, "blurmy_user_installed", return_value=False), \
             patch.object(server, "blurmy_system_installed", return_value=False), \
             patch.object(server, "blurmy_settings_present", return_value=False), \
             patch.object(server, "shell_enabled_extensions",
                          side_effect=server.AppError("Comando não encontrado: dconf", 500)):
            state = server.blurmy_state()
        self.assertFalse(state["enabled"])
        self.assertFalse(state["active"])

    def test_shell_enabled_extensions_survives_missing_dconf(self):
        with patch.object(server, "run_cmd",
                          side_effect=server.AppError("Comando não encontrado: dconf", 500)):
            self.assertEqual(server.shell_enabled_extensions(), [])

    def test_install_action_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = self._bundle(root)
            target = root / "user-ext" / server.BLURMY_UUID
            state = {
                "uuid": server.BLURMY_UUID,
                "installed": True,
                "enabled": True,
                "active": True,
            }
            with patch.object(server, "DRY_RUN", False), \
                 patch.object(server, "BLURMY_BUNDLE_ROOT", bundle), \
                 patch.object(server, "BLURMY_BUNDLE_DIR", bundle / server.BLURMY_UUID), \
                 patch.object(server, "BLURMY_PRESET", bundle / "preset.dconf"), \
                 patch.object(server, "BLURMY_DIR", target), \
                 patch.object(server, "blurmy_apply_preset", return_value=True) as apply_preset, \
                 patch.object(server, "blurmy_enable", return_value=True) as enable, \
                 patch.object(server, "blurmy_state", return_value=state), \
                 patch.object(server, "build_state", return_value={"blurmy": state}):
                result = server.blurmy_install_action({"preset": True, "enable": True})
                self.assertIn("preset", result["message"])
                self.assertTrue(result["preset_applied"])
                self.assertEqual(result["blurmy"], state)
                self.assertEqual(result["state"], {"blurmy": state})
                apply_preset.assert_called_once()
                enable.assert_called_once()
            with patch.object(server, "blurmy_bundled", return_value=False):
                with self.assertRaises(server.AppError):
                    server.blurmy_install_action({})
                with self.assertRaises(server.AppError):
                    server.blurmy_install_action("x")


if __name__ == "__main__":
    unittest.main()
