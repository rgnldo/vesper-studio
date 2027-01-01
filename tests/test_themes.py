"""Listagem de temas: GTK 3 legado não deve aparecer na lista do Vesper."""
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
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
                          return_value=compat), \
             patch.object(server, "gtk_css_compatibility",
                          return_value={"compatible": True, "css_errors": 0, "reason": "ok"}):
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
                          return_value=[(self.root, "Sistema")]), \
             patch.object(server, "gtk_css_compatibility",
                          return_value={"compatible": True, "css_errors": 0, "reason": "ok"}):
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

    def test_adwaita_thumbnail_preserves_gtk_layer(self):
        options = dict.fromkeys(("shell", "gtk", "icons", "cursors", "color_schemes", "accent_colors"), [])
        with patch.object(server, "scan_themes", return_value=options), \
             patch.object(server, "user_theme_schema_available", return_value=True), \
             patch.object(server, "gsettings_set_string") as write, \
             patch.object(server, "sync_libadwaita_layer") as sync, \
             patch.object(server, "build_state", return_value={}):
            server.apply_theme({"shell_theme": ""})
        write.assert_called_once_with("org.gnome.shell.extensions.user-theme", "name", "")
        sync.assert_not_called()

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

    def test_state_includes_fonts(self):
        values = {
            "font-name": "Cantarell 11",
            "document-font-name": "Cantarell 11",
            "monospace-font-name": "Source Code Pro 11",
            "titlebar-font": "Cantarell Bold 11",
            "font-antialiasing": "rgba",
            "font-hinting": "full",
        }
        with patch.object(
            server, "gsettings_get_string",
            side_effect=lambda schema, key: "appmenu:minimize,maximize,close"
            if key == "button-layout" else values.get(key, ""),
        ), patch.object(server, "gsettings_get_raw", return_value="1.0"), \
             patch.object(server, "gsettings_get_bool", return_value=False):
            state = server.desktop_tweaks_state()
        self.assertEqual(state["fonts"], {
            "interface": "Cantarell 11",
            "document": "Cantarell 11",
            "monospace": "Source Code Pro 11",
            "titlebar": "Cantarell Bold 11",
            "titlebar_uses_system": False,
            "antialiasing": "rgba",
            "hinting": "full",
        })

    def test_apply_fonts_updates_gsettings(self):
        writes = []
        variants = []
        with patch.object(server, "gsettings_set_string",
                          side_effect=lambda schema, key, value: writes.append((schema, key, value))), \
             patch.object(server, "gsettings_set_variant",
                          side_effect=lambda schema, key, value: variants.append((schema, key, value))), \
             patch.object(server, "desktop_tweaks_state", return_value={"fonts": {}}), \
             patch.object(server, "build_state", return_value={"desktop_tweaks": {}}):
            result = server.apply_desktop_tweaks({
                "fonts": {
                    "interface": "Cantarell 12",
                    "monospace": "JetBrains Mono 10.5",
                    "titlebar": "Cantarell Bold 11",
                    "antialiasing": "rgba",
                    "hinting": "full",
                },
            })
        self.assertEqual(writes, [
            ("org.gnome.desktop.interface", "font-name", "Cantarell 12"),
            ("org.gnome.desktop.interface", "monospace-font-name", "JetBrains Mono 10.5"),
            ("org.gnome.desktop.wm.preferences", "titlebar-font", "Cantarell Bold 11"),
            ("org.gnome.desktop.interface", "font-antialiasing", "rgba"),
            ("org.gnome.desktop.interface", "font-hinting", "full"),
        ])
        self.assertEqual(variants, [
            ("org.gnome.desktop.wm.preferences", "titlebar-uses-system-font", False),
        ])
        self.assertIn("fonte da interface", result["message"])

    def test_apply_fonts_accepts_pango_weight_suffix(self):
        writes = []
        with patch.object(server, "gsettings_set_string",
                          side_effect=lambda schema, key, value: writes.append((schema, key, value))), \
             patch.object(server, "gsettings_set_variant"), \
             patch.object(server, "desktop_tweaks_state", return_value={"fonts": {}}), \
             patch.object(server, "build_state", return_value={"desktop_tweaks": {}}):
            server.apply_desktop_tweaks({"fonts": {
                "titlebar": "Adwaita Sans Bold 12 @wght=700",
                "titlebar_uses_system": True,
            }})
        self.assertIn(
            ("org.gnome.desktop.wm.preferences", "titlebar-font", "Adwaita Sans Bold 12 @wght=700"),
            writes,
        )

    def test_apply_fonts_rejects_invalid_values_without_writes(self):
        invalid = [
            {"interface": "Cantarell"},
            {"interface": ""},
            {"interface": "Cantarell 11\nmalicioso"},
            {"hinting": "bad"},
            {"antialiasing": "subpixel"},
            {"titlebar_uses_system": "sim"},
        ]
        for fonts in invalid:
            with self.subTest(fonts=fonts):
                with patch.object(server, "gsettings_set_string") as set_string:
                    with self.assertRaises(server.AppError):
                        server.apply_desktop_tweaks({"fonts": fonts})
                set_string.assert_not_called()
        for payload in ({"fonts": "x"}, {"fonts": {}}):
            with self.subTest(payload=payload):
                with self.assertRaises(server.AppError):
                    server.apply_desktop_tweaks(payload)


class StartupAppsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.apps = self.root / "applications"
        self.apps.mkdir()
        self.config = self.root / "config"
        self.config.mkdir()
        for patcher in (
            patch.object(server, "CONFIG_HOME", self.config),
            patch.object(server, "APPLICATION_DIRS", (self.apps,)),
            patch.object(server, "build_state", return_value={}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _candidate(self, filename, text):
        (self.apps / filename).write_text(text, encoding="utf-8")

    def test_state_lists_autostart_items_and_candidates(self):
        self._candidate("vlc.desktop", "[Desktop Entry]\nType=Application\nName=VLC\nComment=Player\nExec=vlc %U\n")
        self._candidate("oculto.desktop", "[Desktop Entry]\nType=Application\nName=Oculto\nExec=oculto\nNoDisplay=true\n")
        autostart = self.config / "autostart"
        autostart.mkdir()
        (autostart / "app.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Meu App\nExec=meu-app\nX-GNOME-Autostart-enabled=false\n",
            encoding="utf-8",
        )
        state = server.startup_state()
        self.assertEqual([item["name"] for item in state["items"]], ["Meu App"])
        self.assertFalse(state["items"][0]["enabled"])
        self.assertEqual([item["name"] for item in state["candidates"]], ["VLC"])
        self.assertEqual(state["candidates"][0]["exec"], "vlc %U")

    def test_add_installed_copies_name_and_exec(self):
        self._candidate("vlc.desktop", "[Desktop Entry]\nType=Application\nName=VLC\nComment=Player\nExec=vlc %U\nIcon=vlc\n")
        result = server.startup_apps_add({"id": "vlc.desktop"})
        target = self.config / "autostart" / "vlc.desktop"
        self.assertTrue(target.is_file())
        data = server._parse_desktop_entry(target)
        self.assertEqual(data["Name"], "VLC")
        self.assertEqual(data["Exec"], "vlc %U")
        self.assertEqual(data["Icon"], "vlc")
        self.assertIn("VLC", result["message"])
        self.assertEqual(result["startup"]["items"][0]["id"], "vlc.desktop")

    def test_add_custom_command_and_reject_duplicate(self):
        server.startup_apps_add({"name": "Meu App", "command": "flatpak run org.exemplo.App"})
        target = self.config / "autostart" / "vesper-meu-app.desktop"
        self.assertTrue(target.is_file())
        data = server._parse_desktop_entry(target)
        self.assertEqual(data["Name"], "Meu App")
        self.assertEqual(data["Exec"], "flatpak run org.exemplo.App")
        with self.assertRaises(server.AppError):
            server.startup_apps_add({"name": "Meu App", "command": "flatpak run org.exemplo.App"})

    def test_toggle_and_remove(self):
        autostart = self.config / "autostart"
        autostart.mkdir()
        path = autostart / "app.desktop"
        path.write_text("[Desktop Entry]\nType=Application\nName=App\nExec=app\n", encoding="utf-8")
        server.startup_apps_toggle({"id": "app.desktop", "enabled": False})
        data = server._parse_desktop_entry(path)
        self.assertEqual(data["X-GNOME-Autostart-enabled"], "false")
        self.assertEqual(data["Hidden"], "true")
        self.assertFalse(server.startup_state()["items"][0]["enabled"])
        server.startup_apps_toggle({"id": "app.desktop", "enabled": True})
        data = server._parse_desktop_entry(path)
        self.assertEqual(data["X-GNOME-Autostart-enabled"], "true")
        self.assertEqual(data["Hidden"], "false")
        self.assertTrue(server.startup_state()["items"][0]["enabled"])
        result = server.startup_apps_remove({"id": "app.desktop"})
        self.assertFalse(path.exists())
        self.assertEqual(result["startup"]["items"], [])
        with self.assertRaises(server.AppError):
            server.startup_apps_remove({"id": "app.desktop"})

    def test_rejects_invalid_inputs(self):
        for payload in (
            {"id": "../evil.desktop"},
            {"id": "nope.desktop"},
            {"name": "X", "command": "a\nb"},
            {"name": "", "command": "x"},
            {"name": "X", "command": ""},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(server.AppError):
                    server.startup_apps_add(payload)
        for payload in ({"id": "../x.desktop", "enabled": False},
                        {"id": "app.desktop", "enabled": "sim"}):
            with self.subTest(payload=payload):
                with self.assertRaises(server.AppError):
                    server.startup_apps_toggle(payload)


class LayerDetectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "config"
        self.config.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()
        self.theme = self.root / "theme"
        (self.theme / "gtk-4.0").mkdir(parents=True)
        (self.theme / "gtk-4.0" / "gtk.css").write_text("theme", encoding="utf-8")
        self.layer_file = self.state / "layer.json"
        for patcher in (
            patch.object(server, "GTK4_CONFIG_DIR", self.config),
            patch.object(server, "STATE_DIR", self.state),
            patch.object(server, "LAYER_STATE_FILE", self.layer_file),
            patch.object(server, "DRY_RUN", False),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_stale_record_with_user_file_is_not_active(self):
        self.layer_file.write_text(
            f'{{"installed": true, "theme": "theme", "path": "{self.theme}"}}',
            encoding="utf-8",
        )
        (self.config / "gtk.css").write_text("user", encoding="utf-8")
        self.assertIsNone(server.active_layer_theme())
        self.assertFalse(server.layer_status()["installed"])

    def test_user_symlink_is_preserved_as_backup(self):
        target = self.root / "custom.css"
        target.write_text("custom", encoding="utf-8")
        link = self.config / "gtk.css"
        link.symlink_to(target)
        server._run_layer_links(self.theme, "install")
        self.assertEqual(link.resolve(), (self.theme / "gtk-4.0" / "gtk.css").resolve())
        backup = self.config / "gtk.css.layer-backup"
        self.assertTrue(backup.is_symlink())
        self.assertEqual(backup.resolve(), target)
        server._run_layer_links(self.theme, "uninstall")
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), target)


if __name__ == "__main__":
    unittest.main()


class GtkCssCompatibilityTests(unittest.TestCase):
    """O parser do GTK instalado decide se o CSS GTK 4 pode ser oferecido."""

    def setUp(self):
        if not shutil.which("gjs"):
            self.skipTest("gjs indisponível")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def _theme(self, name, css, dark=None, extra=None):
        theme = self.root / name
        (theme / "gtk-4.0").mkdir(parents=True)
        (theme / "gtk-4.0" / "gtk.css").write_text(css, encoding="utf-8")
        if dark is not None:
            (theme / "gtk-4.0" / "gtk-dark.css").write_text(dark, encoding="utf-8")
        for file, body in (extra or {}).items():
            (theme / "gtk-4.0" / file).write_text(body, encoding="utf-8")
        return theme

    def test_valid_and_invalid_css_are_classified(self):
        good = self._theme("Bom", "window { color: #fff; background-color: rgba(0,0,0,.5); }\n")
        bad = self._theme("Ruim", "window { color: notacolor; }\n")
        self.assertTrue(server.gtk_css_compatibility(good)["compatible"])
        result = server.gtk_css_compatibility(bad)
        self.assertFalse(result["compatible"])
        self.assertGreaterEqual(result["css_errors"], 1)
        self.assertIn("Incompatível", result["reason"])

    def test_broken_dark_variant_is_rejected(self):
        theme = self._theme("Escuro", "window { color: #fff; }\n", dark="window { color: nope; }\n")
        result = server.gtk_css_compatibility(theme)
        self.assertFalse(result["compatible"])
        self.assertIn("gtk-dark.css", result["reason"])

    def test_import_that_fails_when_linked_is_rejected(self):
        theme = self._theme("Importado", '@import url("colors.css");\nwindow { color: red; }\n')
        self.assertFalse(server.gtk_css_compatibility(theme)["compatible"])
        (theme / "gtk-4.0" / "colors.css").write_text("window { color: blue; }\n", encoding="utf-8")
        self.assertFalse(server.gtk_css_compatibility(theme)["compatible"])
        (theme / "gtk-4.0" / "colors.css").unlink()
        theme2 = self._theme("ComCores", '@import url("colors.css");\nwindow { color: red; }\n',
                             extra={"colors.css": "window { color: blue; }\n"})
        # A camada em ~/.config/gtk-4.0 não cria link para colors.css.
        self.assertFalse(server.gtk_css_compatibility(theme2)["compatible"])

    def test_missing_validator_fails_closed(self):
        theme = self._theme("SemValidador", "window { color: red; }\n")
        with patch.object(server.shutil, "which", return_value=None):
            result = server.gtk_css_compatibility(theme)
        self.assertFalse(result["compatible"])
        self.assertIn("não validado", result["reason"])

    def test_incompatible_theme_is_hidden_and_not_applied(self):
        bad = self._theme("Antigo", "window { color: notacolor; }\n")
        options = {
            "gtk": [{"name": "Adwaita", "source": "Integrado", "path": ""}],
            "gtk_incompatible": [{
                "name": "Antigo", "source": "Usuário", "path": str(bad),
                "compatible": False, "css_errors": 1, "reason": "Incompatível com GTK 4.24.",
            }],
            "shell": [], "shell_incompatible": [], "icons": [], "cursors": [],
            "color_schemes": [], "accent_colors": [],
        }
        with patch.object(server, "scan_themes", return_value=options), \
             patch.object(server, "gtk_css_compatibility",
                          return_value={"compatible": False, "css_errors": 1, "reason": "Incompatível com GTK 4.24."}), \
             patch.object(server, "gsettings_set_string") as write:
            with patch.object(server, "theme_search_dirs",
                              return_value=[(self.root, "Usuário")]), \
                 patch.object(server, "shell_theme_compatibility",
                              return_value={"compatible": True, "coverage": 100, "reason": "ok"}):
                scanned = server.scan_themes()
            self.assertEqual([entry["name"] for entry in scanned["gtk"]], ["Adwaita"])
            self.assertEqual([entry["name"] for entry in scanned["gtk_incompatible"]], ["Antigo"])
            with self.assertRaises(server.AppError) as caught:
                server.apply_theme({"gtk_theme": "Antigo"})
            write.assert_not_called()
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("não foi aplicado", str(caught.exception))

    def test_layer_activation_rejects_incompatible_theme_and_preserves_current(self):
        current = self._theme("Atual", "window { color: #fff; }\n")
        target = self._theme("Quebrado", "window { color: notacolor; }\n")
        with patch.object(server, "DRY_RUN", False), \
             patch.object(server, "active_layer_theme", return_value=current), \
             patch.object(server, "_run_layer_script") as script, \
             patch.object(server, "_run_layer_links") as links:
            with self.assertRaises(server.AppError) as caught:
                server.sync_libadwaita_layer(target)
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("preservado", str(caught.exception))
        script.assert_not_called()
        links.assert_not_called()

    def test_curated_feed_rejects_incompatible_gtk_css(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("Tema/gtk-4.0/gtk.css", "window { color: notacolor; }")
        payload = archive.getvalue()

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        item = {
            "id": "curado-teste", "name": "Curado Teste", "repo": "exemplo/tema",
            "asset_kind": "release", "asset_prefix": "tema", "gnome": [51],
            "install_root": "themes",
        }
        reason = "Incompatível com GTK 4.24: 1 erro(s) de CSS em gtk.css, linha 1."
        with patch.object(server, "THEME_ICON_FEED", [item]), \
             patch.object(server, "shell_version_info", return_value={"major": 51, "display": "51.2"}), \
             patch.object(server, "github_latest_release", return_value={
                 "tag_name": "v1",
                 "assets": [{"name": "tema-v1.zip", "browser_download_url": "https://example.invalid/tema-v1.zip"}],
             }), \
             patch.object(server.urllib.request, "urlopen", return_value=Response(payload)), \
             patch.object(server, "HOME", self.root / "home"), \
             patch.object(server, "DRY_RUN", False), \
             patch.object(server, "gtk_css_compatibility",
                          return_value={"compatible": False, "css_errors": 1, "reason": reason}):
            with self.assertRaises(server.AppError) as caught:
                server.theme_feed_install({"id": "curado-teste"})
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("não foi instalado", str(caught.exception))
        self.assertFalse((self.root / "home" / ".themes" / "Tema").exists())
