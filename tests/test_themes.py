"""Listagem de temas: GTK 3 legado não deve aparecer na lista do Vesper."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class ScanThemesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def _theme(self, name, *, gtk3=False, gtk4=False, shell=False):
        theme = self.root / name
        theme.mkdir(parents=True)
        if gtk3:
            (theme / "gtk-3.0").mkdir()
            (theme / "gtk-3.0" / "gtk.css").write_text("", encoding="utf-8")
        if gtk4:
            (theme / "gtk-4.0").mkdir()
            (theme / "gtk-4.0" / "gtk.css").write_text("", encoding="utf-8")
        if shell:
            (theme / "gnome-shell").mkdir()
            (theme / "gnome-shell" / "gnome-shell.css").write_text("", encoding="utf-8")
        return theme

    def test_gtk3_only_legacy_themes_are_not_listed(self):
        self._theme("legacy", gtk3=True)                  # só GTK 3 (legado)
        self._theme("modern", gtk3=True, gtk4=True)       # GTK 3 + camada GTK 4
        self._theme("full", gtk3=True, gtk4=True, shell=True)
        self._theme("shell-only", shell=True)
        compat = {"compatible": True, "coverage": 100, "reason": "ok"}
        with patch.object(server, "theme_search_dirs",
                          return_value=[(self.root, "Usuário")]), \
             patch.object(server, "shell_theme_compatibility",
                          return_value=compat):
            options = server.scan_themes()

        gtk_names = {entry["name"] for entry in options["gtk"]}
        shell_names = {entry["name"] for entry in options["shell"]}
        self.assertIn("Adwaita", gtk_names)
        self.assertIn("Adwaita-dark", gtk_names)
        self.assertIn("modern", gtk_names)
        self.assertIn("full", gtk_names)
        self.assertNotIn("legacy", gtk_names)
        self.assertNotIn("shell-only", gtk_names)
        self.assertEqual(shell_names, {"full", "shell-only"})

    def test_catppuccin_layer_theme_stays_but_gtk3_only_does_not(self):
        # Reproduz o estado do sistema: Default/Emacs só têm gtk-3.0 e não
        # devem aparecer; um tema com gtk-4.0 continua disponível.
        self._theme("Default", gtk3=True)
        self._theme("Emacs", gtk3=True)
        self._theme("catppuccin", gtk3=True, gtk4=True)
        with patch.object(server, "theme_search_dirs",
                          return_value=[(self.root, "Sistema")]):
            gtk_names = {entry["name"] for entry in server.scan_themes()["gtk"]}
        self.assertEqual(gtk_names - {"Adwaita", "Adwaita-dark"}, {"catppuccin"})


class ShellVersionAndResetTests(unittest.TestCase):
    def test_shell_version_ignores_command_failure_output(self):
        failed = subprocess.CompletedProcess(
            ["gnome-shell", "--version"],
            1,
            "",
            "gnome-shell: /lib/x86_64-linux-gnu/libstdc++.so.6: version `GLIBCXX_3.4.32' not found",
        )
        server.shell_version_info.cache_clear()
        with patch.object(server.subprocess, "run", return_value=failed):
            info = server.shell_version_info()
        server.shell_version_info.cache_clear()
        self.assertEqual(info["display"], "")
        self.assertIsNone(info["major"])

    def test_shell_version_parses_stdout(self):
        ok = subprocess.CompletedProcess(["gnome-shell", "--version"], 0, "GNOME Shell 51.2\n", "")
        server.shell_version_info.cache_clear()
        with patch.object(server.subprocess, "run", return_value=ok):
            info = server.shell_version_info()
        server.shell_version_info.cache_clear()
        self.assertEqual(info, {"display": "51.2", "major": 51})

    def test_reset_shell_theme_only_clears_user_theme_name(self):
        with patch.object(server, "user_theme_schema_available", return_value=True), \
             patch.object(server, "gsettings_set_string") as set_string, \
             patch.object(server, "build_state", return_value={"theme": {}}), \
             patch.object(server.time, "sleep"):
            result = server.reset_shell_theme()
        set_string.assert_called_once_with(
            "org.gnome.shell.extensions.user-theme", "name", ""
        )
        self.assertIn("padrão do GNOME", result["message"])
        self.assertEqual(result["state"], {"theme": {}})

    def test_reset_shell_theme_without_user_theme_schema(self):
        with patch.object(server, "user_theme_schema_available", return_value=False), \
             patch.object(server, "gsettings_set_string") as set_string, \
             patch.object(server, "build_state", return_value={"theme": {}}):
            result = server.reset_shell_theme()
        set_string.assert_not_called()
        self.assertIn("já está no padrão", result["message"])


class DesktopTweaksTests(unittest.TestCase):
    def test_state_parses_buttons_layout_and_scale(self):
        with patch.object(
            server, "gsettings_get_string",
            side_effect=lambda schema, key: "appmenu:minimize,close" if key == "button-layout" else "",
        ), patch.object(server, "gsettings_get_raw", return_value="1.25"), \
             patch.object(
                 server, "gsettings_get_bool",
                 side_effect=lambda schema, key: key in {"clock-show-date", "show-battery-percentage"},
             ):
            state = server.desktop_tweaks_state()
        self.assertEqual(state["buttons"], {"minimize": True, "maximize": False, "close": True})
        self.assertEqual(state["text_scaling"], 1.25)
        self.assertTrue(state["clock_show_date"])
        self.assertFalse(state["clock_show_seconds"])
        self.assertTrue(state["battery_percentage"])

    def test_state_invalid_scale_falls_back_to_default(self):
        with patch.object(server, "gsettings_get_string", return_value=":minimize,maximize,close"), \
             patch.object(server, "gsettings_get_raw", return_value="abc"), \
             patch.object(server, "gsettings_get_bool", return_value=False):
            state = server.desktop_tweaks_state()
        self.assertEqual(state["text_scaling"], 1.0)
        self.assertEqual(state["buttons"], {"minimize": True, "maximize": True, "close": True})

    def test_apply_updates_button_layout_scale_and_toggles(self):
        writes = []
        with patch.object(server, "gsettings_get_string", return_value="appmenu:minimize,maximize,close"), \
             patch.object(server, "gsettings_set_string",
                          side_effect=lambda schema, key, value: writes.append((schema, key, value))), \
             patch.object(server, "gsettings_set_variant",
                          side_effect=lambda schema, key, value: writes.append((schema, key, value))), \
             patch.object(server, "desktop_tweaks_state", return_value={"buttons": {}}), \
             patch.object(server, "build_state", return_value={"desktop_tweaks": {}}):
            result = server.apply_desktop_tweaks({
                "buttons": {"minimize": True, "close": True},
                "clock_show_seconds": True,
                "text_scaling": 1.15,
            })
        self.assertIn(("org.gnome.desktop.wm.preferences", "button-layout", "appmenu:minimize,close"), writes)
        self.assertIn(("org.gnome.desktop.interface", "text-scaling-factor", 1.15), writes)
        self.assertIn(("org.gnome.desktop.interface", "clock-show-seconds", True), writes)
        self.assertIn("Ajustes do GNOME", result["message"])

    def test_apply_rejects_invalid_values(self):
        for payload in ("x", {}, {"text_scaling": 9}, {"text_scaling": True},
                        {"buttons": "x"}, {"clock_show_seconds": "yes"}):
            with self.subTest(payload=payload):
                with self.assertRaises(server.AppError):
                    server.apply_desktop_tweaks(payload)


if __name__ == "__main__":
    unittest.main()
