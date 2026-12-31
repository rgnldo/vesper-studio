"""Listagem de temas: GTK 3 legado não deve aparecer na lista do Vesper."""
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
