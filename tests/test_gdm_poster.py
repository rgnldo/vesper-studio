"""Poster do GDM: snippet dconf e caminhos, sem escrever fora do usuário."""
from contextlib import ExitStack
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class GdmPosterTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.work = Path(self.stack.enter_context(
            __import__("tempfile").TemporaryDirectory(prefix="vesper-gdm-")))
        self.stack.enter_context(patch.object(server, "GDM_POSTER", self.work / "poster.jpg"))
        self.stack.enter_context(patch.object(server, "STATE_DIR", self.work / "state"))
        self.stack.enter_context(patch.object(server, "DRY_RUN", False))
        self.stack.enter_context(patch.object(server, "GDM_DCONF_DIR", self.work / "dconf.d"))
        # Nunca aplicar de verdade nos testes.
        self.stack.enter_context(patch.object(server.os, "access", lambda *a, **k: False))

    def test_snippet_content_points_to_poster(self):
        uri = (self.work / "poster.jpg").as_uri()
        snippet = server._gdm_write_snippet(uri)
        text = snippet.read_text(encoding="utf-8")
        self.assertEqual(
            text,
            "# Gerado pelo Vesper — fundo estático da tela de login (GDM).\n"
            "# A tela de login não reproduz vídeo; este quadro vem do vídeo atual.\n"
            "[org/gnome/desktop/background]\n"
            f"picture-uri='{uri}'\n"
            f"picture-uri-dark='{uri}'\n"
            "picture-options='zoom'\n",
        )

    def test_generate_from_image_copies_and_reports_commands(self):
        source = self.work / "source.png"
        from PIL import Image
        Image.new("RGB", (40, 24), (10, 90, 160)).save(source)
        self.stack.enter_context(patch.object(
            server, "live_wallpaper_state",
            lambda: {"current": {"video_path": ""}}))
        self.stack.enter_context(patch.object(
            server, "wallpaper_state",
            lambda: {"current": {"file": str(source)}}))
        # A fonte do teste vive fora de HOME; o guardião de caminho é
        # testado pelo próprio servidor em produção.
        self.stack.enter_context(patch.object(
            server, "within_root", lambda path, root: True))
        result = server.gdm_generate_poster({})
        self.assertTrue(result["ok"])
        self.assertFalse(result["applied"])
        self.assertTrue(Path(result["state"]["gdm"]["poster_path"]).is_file())
        self.assertEqual(result["commands"], server.gdm_apply_commands())
        self.assertEqual(len(result["commands"]), 2)
        self.assertIn("dconf update", result["commands"][1])

    def test_generate_without_source_raises(self):
        self.stack.enter_context(patch.object(
            server, "live_wallpaper_state", lambda: {"current": {}}))
        self.stack.enter_context(patch.object(
            server, "wallpaper_state", lambda: {"current": {}}))
        with self.assertRaises(server.AppError):
            server.gdm_generate_poster({})

    def test_gdm_state_reports_no_video_support(self):
        state = server.gdm_state()
        self.assertFalse(state["supports_video"])
        self.assertIn("poster_path", state)
        self.assertFalse(state["can_apply"])


if __name__ == "__main__":
    unittest.main()
