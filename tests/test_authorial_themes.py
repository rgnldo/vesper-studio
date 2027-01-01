"""Temas autorais Vesper: catálogo, recolorização e camada GTK4 (sem tocar no sistema)."""
import json
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server
import authorial_themes as authorial

# CSS mínimo com a mesma estrutura de tokens do tema padrão do GNOME Shell:
# neutras (incluindo white/black e sombras translúcidas) + coloridas
# (laranja/amarelo/vermelho).
FIXTURE_CSS = """
.panel { background-color: #222226; color: #ffffff; }
.root { background-color: #000000; color: #ffffff; }
.panel .panel-button:hover { background-color: rgba(0, 0, 0, 0.2); }
.quick-toggle { background-color: #3584e4; color: white; }
.quick-toggle:checked { background-color: #ff7800; }
.warning { color: #cd9309; background-color: rgba(205, 147, 9, 0.1); }
.error { color: #e01b24; background-color: #a11722; }
.muted { color: #9a9996; }
.shadow { box-shadow: 0 2px 4px rgba(0, 0, 0, 0.3); }
.transparent { background-color: transparent; }
"""

BUILTIN_IDS = (
    "nord/night",
    "catppuccin/mocha",
    "catppuccin/latte",
    "liquid-glass/night",
)


def builtin_path(theme_id: str) -> Path:
    family, variant = theme_id.split("/")
    return authorial.CATALOG_DIR / family / f"{variant}.json"


class AuthorialCatalogTests(unittest.TestCase):
    def test_catalog_contains_authorial_themes(self):
        state = {item["id"]: item for item in authorial.catalog_state()}
        expected = {
            "nord/night": "Vesper Nord",
            "catppuccin/mocha": "Vesper Catppuccin Mocha",
            "catppuccin/latte": "Vesper Catppuccin Latte",
            "liquid-glass/night": "Vesper Liquid Glass",
        }
        for theme_id, name in expected.items():
            self.assertIn(theme_id, state)
            self.assertEqual(state[theme_id]["name"], name)
            self.assertEqual(len(state[theme_id]["swatches"]), 6)
        self.assertEqual(state["catppuccin/latte"]["appearance"], "light")
        self.assertEqual(state["nord/night"]["appearance"], "dark")

    def test_catalog_palettes_have_readable_contrast(self):
        for theme_id in BUILTIN_IDS:
            definition = authorial._load_definition(builtin_path(theme_id))
            theme = definition["theme"]
            fg = authorial._parse_hex(theme["foreground"])
            bg = authorial._parse_hex(theme["background"])
            primary = authorial._parse_hex(theme["primary"])
            on_primary = authorial._parse_hex(theme["primary_foreground"])
            with self.subTest(theme=theme_id):
                self.assertGreaterEqual(authorial.contrast_ratio(fg, bg), 4.5)
                self.assertGreaterEqual(authorial.contrast_ratio(primary, on_primary), 4.5)

    def test_invalid_or_incomplete_themes_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "meu").mkdir()
            (root / "meu" / "tema.json").write_text(
                json.dumps({"name": "Vesper Quebrado", "theme": {"background": "#000000"}}),
                encoding="utf-8",
            )
            valid = json.loads(builtin_path("nord/night").read_text(encoding="utf-8"))
            valid["name"] = "Vesper Teste"
            (root / "meu" / "ok.json").write_text(
                json.dumps(valid, ensure_ascii=False), encoding="utf-8"
            )
            with patch.object(authorial, "USER_CATALOG_DIR", root):
                ids = {item["id"] for item in authorial.catalog_state()}
        self.assertNotIn("meu/tema", ids)
        self.assertIn("meu/ok", ids)

    def test_invalid_name_and_unknown_theme_are_rejected(self):
        with self.assertRaises(authorial.AuthorialThemeError):
            authorial.generate_theme("nao/existe", install_dir="/tmp/never-vesper")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "x").mkdir()
            bad = json.loads(builtin_path("nord/night").read_text(encoding="utf-8"))
            bad["name"] = "../Escape"
            (root / "x" / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
            with patch.object(authorial, "USER_CATALOG_DIR", root):
                with self.assertRaises(authorial.AuthorialThemeError):
                    authorial.generate_theme("x/bad", install_dir=tmp)


class AuthorialRecolorTests(unittest.TestCase):
    def test_recolor_preserves_structure_and_replaces_all_colors(self):
        definition = authorial._load_definition(builtin_path("nord/night"))
        out = authorial.recolor_shell_css(FIXTURE_CSS, definition)
        # mesmas classes -> cobertura do Shell preservada
        self.assertEqual(server.css_class_names(out), server.css_class_names(FIXTURE_CSS))
        # nenhum token de cor do tema padrão sobra
        for old in ("#222226", "#3584e4", "#ff7800", "#cd9309", "#e01b24", "#a11722", "white", "black"):
            self.assertNotIn(old, out)
        self.assertIn("transparent", out)
        self.assertIn(".shadow", out)
        # neutros extremos viram fundo/texto do tema
        self.assertIn("#2e3440", out)  # background (preto)
        self.assertIn("#eceff4", out)  # foreground (branco)
        # todos os tokens continuam cores CSS válidas (hex/rgba)
        source_tokens = [m.group(0) for m in authorial._CSS_TOKEN.finditer(FIXTURE_CSS)]
        out_tokens = [m.group(0) for m in authorial._CSS_TOKEN.finditer(out)]
        self.assertEqual(len(out_tokens), len(source_tokens))
        for token in out_tokens:
            rgb, alpha = authorial._parse_css_token(token)
            self.assertEqual(len(rgb), 3)
            self.assertTrue(0.0 <= alpha <= 1.0)

    def test_light_theme_maps_neutrals_in_reverse(self):
        definition = authorial._load_definition(builtin_path("catppuccin/latte"))
        out = authorial.recolor_shell_css(FIXTURE_CSS, definition)
        self.assertIn("#eff1f5", out)  # fundo claro
        self.assertIn("#4c4f69", out)  # texto escuro
        self.assertIn("#1e66f5", out)  # info: o azul do quick-toggle vira o blue do Latte
        self.assertEqual(server.css_class_names(out), server.css_class_names(FIXTURE_CSS))

    def test_liquid_glass_translucency_keeps_text_opaque(self):
        definition = authorial._load_definition(builtin_path("liquid-glass/night"))
        out = authorial.recolor_shell_css(FIXTURE_CSS, definition)
        self.assertRegex(out, r"rgba\(\d+, \d+, \d+, 0\.86\)")
        self.assertIn("#eaf2ff", out)  # texto continua opaco
        css = authorial.build_libadwaita_css(definition)
        self.assertIn("@define-color window_bg_color rgba(", css)
        self.assertIn("--window-bg-color: rgba(", css)
        self.assertIn("#eaf2ff", css)


class AuthorialPreviewTests(unittest.TestCase):
    def test_preview_svg_is_valid_and_uses_palette(self):
        import xml.etree.ElementTree as ET

        for theme_id in BUILTIN_IDS:
            svg = authorial.preview_for(theme_id)
            self.assertTrue(svg.startswith("<svg"))
            root = ET.fromstring(svg)
            self.assertEqual(root.attrib.get("viewBox"), "0 0 320 200")
            palette = authorial._load_definition(builtin_path(theme_id))["theme"]
            for color in (
                palette["background"], palette["primary"], palette["selection"],
                palette["error"], palette["warning"], palette["success"],
            ):
                self.assertIn(color, svg, (theme_id, color))

    def test_preview_for_unknown_theme_raises(self):
        with self.assertRaises(authorial.AuthorialThemeError):
            authorial.preview_for("nao/existe")

    def test_liquid_glass_preview_has_glass_highlight(self):
        svg = authorial.preview_for("liquid-glass/night")
        self.assertIn('opacity="0.07"', svg)


class AuthorialLayerTests(unittest.TestCase):
    def test_libadwaita_layer_has_named_colors_and_vars(self):
        definition = authorial._load_definition(builtin_path("nord/night"))
        css = authorial.build_libadwaita_css(definition)
        self.assertIn("@define-color window_bg_color #2e3440;", css)
        self.assertIn("@define-color accent_bg_color #88c0d0;", css)
        self.assertIn("@define-color accent_fg_color #2e3440;", css)
        self.assertIn("--window-bg-color: #2e3440;", css)
        self.assertIn("--accent-bg-color: #88c0d0;", css)
        names = set(re.findall(r"@define-color ([a-z_]+)", css))
        for required in (
            "window_bg_color", "window_fg_color", "view_bg_color", "view_fg_color",
            "headerbar_bg_color", "headerbar_fg_color", "sidebar_bg_color", "sidebar_fg_color",
            "card_bg_color", "card_fg_color", "popover_bg_color", "dialog_bg_color",
            "thumbnail_bg_color", "shade_color", "destructive_bg_color",
            "success_bg_color", "warning_bg_color", "error_bg_color",
        ):
            self.assertIn(required, names)

    def test_samples_are_local_and_decode_cursor(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                server, "icon_search_dirs", return_value=[(Path(tmp), "Usuário")]):
            folder = Path(tmp) / "Example/scalable/places"
            folder.mkdir(parents=True)
            (folder / "folder.svg").write_text("<svg/>")
            self.assertEqual(server.theme_sample("icons", "Example"), (b"<svg/>", "image/svg+xml"))
            (folder / "user-home.svg").write_text("<svg id='home'/>")
            self.assertEqual(server.theme_sample("icons", "Example", "left")[0], b"<svg id='home'/>")
            self.assertIsNone(server.theme_sample("icons", "Example", "../folder"))
            self.assertIsNone(server.theme_sample("icons", "../Example"))
            cursor = Path(tmp) / "Example/cursors/left_ptr"
            cursor.parent.mkdir()
            cursor.write_bytes(b"Xcur")
            self.assertIsNone(server.theme_sample("cursors", "Example"))
            cursor.write_bytes(struct.pack("<4s16I", b"Xcur", 16, 1, 1, 0xfffd0002, 48, 28,
                                           36, 0xfffd0002, 48, 1, 1, 1, 0, 0, 0, 0xffffffff))
            self.assertTrue(server.theme_sample("cursors", "Example")[0].startswith(b"\x89PNG"))

    def test_upgrade_adds_only_missing_gtk3_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            theme = Path(tmp)
            authorial.upgrade_gtk3_layer(theme)
            css = theme / "gtk-3.0/gtk.css"
            self.assertFalse(css.exists())
            (theme / "vesper-theme.json").write_text(json.dumps({
                "generator": "vesper-studio", "name": theme.name, "appearance": "light"}))
            authorial.upgrade_gtk3_layer(theme)
            self.assertIn("Adwaita/gtk.css", css.read_text())
            css.write_text("custom")
            authorial.upgrade_gtk3_layer(theme)
            self.assertEqual(css.read_text(), "custom")

    def test_generate_theme_creates_installable_theme_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(authorial, "stock_shell_css", return_value=FIXTURE_CSS), \
                 patch.object(authorial, "INSTALL_DIR", Path(tmp)):
                info = authorial.generate_theme("catppuccin/mocha", install_dir=tmp)
                theme_dir = Path(info["path"])
                self.assertEqual(theme_dir.name, "Vesper Catppuccin Mocha")
                self.assertIn("Adwaita/gtk-dark.css", (theme_dir / "gtk-3.0/gtk.css").read_text())
                self.assertTrue((theme_dir / "gnome-shell" / "gnome-shell.css").is_file())
                self.assertTrue((theme_dir / "gtk-4.0" / "gtk.css").is_file())
                self.assertTrue((theme_dir / "gtk-4.0" / "gtk-dark.css").is_file())
                self.assertTrue((theme_dir / "index.theme").is_file())
                marker = json.loads((theme_dir / "vesper-theme.json").read_text(encoding="utf-8"))
                self.assertEqual(marker["id"], "catppuccin/mocha")
                self.assertEqual(marker["palette"]["background"], "#1e1e2e")
                self.assertTrue(server.gtk4_layer_available(theme_dir))
                state = {item["id"]: item for item in authorial.catalog_state()}
                self.assertTrue(state["catppuccin/mocha"]["installed"])
                self.assertFalse(state["nord/night"]["installed"])

    def test_server_endpoint_generates_and_returns_state(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(authorial, "INSTALL_DIR", Path(tmp)), \
             patch.object(authorial, "stock_shell_css", return_value=FIXTURE_CSS), \
             patch.object(server, "shell_theme_compatibility",
                          return_value={"compatible": True, "coverage": 100, "reason": "ok"}), \
             patch.object(server, "build_state", return_value={"theme": {}}):
            result = server.authorial_generate({"id": "nord/night"})
            self.assertEqual(result["theme"]["name"], "Vesper Nord")
            self.assertEqual(result["theme"]["coverage"], 100)
            self.assertTrue((Path(tmp) / "Vesper Nord" / "gnome-shell" / "gnome-shell.css").is_file())
            self.assertIn("100", result["message"])
            with self.assertRaises(server.AppError):
                server.authorial_generate({"id": "nao/existe"})
            with self.assertRaises(server.AppError):
                server.authorial_generate("invalido")


    def test_server_endpoint_apply_generates_and_applies(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(authorial, "INSTALL_DIR", Path(tmp)), \
             patch.object(authorial, "stock_shell_css", return_value=FIXTURE_CSS), \
             patch.object(server, "shell_theme_compatibility",
                          return_value={"compatible": True, "coverage": 100, "reason": "ok"}), \
             patch.object(server, "build_state", return_value={"theme": {}}), \
             patch.object(server, "apply_theme",
                          return_value={"ok": True, "message": "ok", "state": {}}) as apply_mock:
            result = server.authorial_apply({"id": "catppuccin/latte"})
            payload = apply_mock.call_args[0][0]
            self.assertEqual(payload["shell_theme"], "Vesper Catppuccin Latte")
            self.assertEqual(payload["gtk_theme"], "Vesper Catppuccin Latte")
            self.assertEqual(payload["color_scheme"], "prefer-light")
            self.assertIn("aplicado", result["message"])
            self.assertTrue((Path(tmp) / "Vesper Catppuccin Latte" / "gtk-4.0" / "gtk.css").is_file())
            with self.assertRaises(server.AppError):
                server.authorial_apply({"id": "nao/existe"})
            with self.assertRaises(server.AppError):
                server.authorial_apply("invalido")


if __name__ == "__main__":
    unittest.main()
