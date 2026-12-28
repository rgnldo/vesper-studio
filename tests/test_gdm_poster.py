"""Poster do GDM: snippet dconf e caminhos, sem escrever fora do usuário."""
from contextlib import ExitStack
from pathlib import Path
import subprocess
import os
import shutil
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
        self.stack.enter_context(patch.object(server, "GDM_SESSION", self.work / "session"))
        self.stack.enter_context(patch.object(server, "GDM_DCONF_DIR", self.work / "dconf.d"))
        self.stack.enter_context(patch.object(
            server, "build_state", side_effect=lambda: {"gdm": server.gdm_state()}))
        # Nunca aplicar de verdade nos testes.
        self.stack.enter_context(patch.object(server.os, "access", lambda *a, **k: False))

    @unittest.skipUnless(server.GDM_THEME.exists() and shutil.which("gjs") and
                         Path("/usr/bin/gresource").exists(), "GNOME Shell + GJS required")
    def test_greeter_overlay(self):
        server.GDM_SESSION.write_text("Requires=org.gnome.Shell@gdm.service\n")
        self.assertTrue(server._gdm_overlay_supported())
        self.assertNotIn("dconf update", server.gdm_apply_commands()[0])
        with patch.object(server, "GDM_OVERLAY", self.work / "theme"), \
             patch.object(server, "GDM_DROPIN", self.work / "unit.d/80-vesper.conf"):
            from PIL import Image
            Image.new("RGB", (8, 8), "blue").save(server.GDM_POSTER)
            script = server._gdm_install_script().replace("/etc/vesper-gdm", str(server.GDM_OVERLAY))
            for _ in range(2):
                subprocess.run(["/bin/sh", "-c", script], input=server.GDM_POSTER.read_bytes(), check=True)
            self.assertEqual(server.GDM_DROPIN.read_text(), server.GDM_UNIT.replace(
                "/etc/vesper-gdm", str(server.GDM_OVERLAY)))
            out = self.work / "runtime"
            subprocess.run(["/bin/sh", server.GDM_OVERLAY / "prepare.sh", out], check=True)
            prefix = "/org/gnome/shell/theme"
            for variant in ("dark", "light"):
                name = f"gnome-shell-{variant}.css"
                original = subprocess.check_output(["gresource", "extract", server.GDM_THEME, f"{prefix}/{name}"])
                self.assertTrue((out / name).read_bytes().startswith(original))
                subprocess.run(["gjs", "-c", f"""
                    const Gio = imports.gi.Gio;
                    Gio.resources_register(Gio.Resource.load('{server.GDM_THEME}'));
                    const file = Gio.File.new_for_uri('resource://{prefix}/{name}');
                    const css = new TextDecoder().decode(file.load_contents(null)[1]);
                    if (!css.includes('poster.jpg')) throw Error('overlay missing');
                """], env={**os.environ, "G_RESOURCE_OVERLAYS": f"{prefix}={out}"}, check=True)
            self.assertFalse((out / "gnome-shell-high-contrast.css").exists())

    def test_snippet_content_points_to_poster(self):
        uri = server.GDM_SYSTEM_POSTER.as_uri()
        snippet = server._gdm_write_snippet(uri)
        text = snippet.read_text(encoding="utf-8")
        self.assertEqual(
            text,
            "# Gerado pelo Vesper — fundo estático da tela de login (GDM).\n"
            "# A tela de login não reproduz vídeo; esta imagem é estática.\n"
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
            lambda: {"current": {"preview_path": str(source)}}))
        # A fonte do teste vive fora de HOME; o guardião de caminho é
        # testado pelo próprio servidor em produção.
        self.stack.enter_context(patch.object(
            server, "within_root", lambda path, root: True))
        result = server.gdm_generate_poster({})
        self.assertTrue(result["ok"])
        self.assertFalse(result["applied"])
        self.assertTrue(Path(result["state"]["gdm"]["poster_path"]).is_file())
        self.assertEqual(result["commands"], server.gdm_apply_commands())
        self.assertEqual(len(result["commands"]), 3)
        self.assertIn("install -D -m 644", result["commands"][0])
        self.assertIn("dconf update", result["commands"][2])
        self.assertIn(server.GDM_SYSTEM_POSTER.as_uri(),
                      (self.work / "state/gdm" / server.GDM_SNIPPET_NAME).read_text())

    def test_auto_ignores_inactive_video_and_rejects_stale_preview(self):
        from PIL import Image
        image = self.work / "photo.png"
        Image.new("RGBA", (32, 16), (255, 0, 0, 0)).save(image)
        video = self.work / "old.mp4"
        video.write_bytes(b"unused")
        with patch.object(server, "HOME", self.work), \
             patch.object(server, "ALLOWED_IMAGE_ROOTS", [self.work]), \
             patch.object(server, "THUMB_CACHE", self.work / "thumbs"), \
             patch.object(server, "live_wallpaper_state", return_value={
                 "active": False, "current": {"video_path": str(video)}}), \
             patch.object(server, "wallpaper_state", return_value={
                 "current": {"preview_path": str(image)}}):
            with self.assertRaisesRegex(server.AppError, "fundo mudou"):
                server.gdm_generate_poster({"source": "auto", "version": "old"})
            self.assertFalse(server.GDM_POSTER.exists())
            result = server.gdm_generate_poster({"expected_path": str(image)})
            self.assertFalse(result["is_video"])
            self.assertIn("?v=", result["state"]["gdm"]["poster_url"])
            with Image.open(server.GDM_POSTER) as poster, Image.open(server.build_thumbnail(image)) as thumb:
                self.assertEqual(poster.getpixel((0, 0)), thumb.getpixel((0, 0)))

    def test_library_selection_and_unlisted_file_rejected(self):
        from PIL import Image
        image = self.work / "library.png"
        Image.new("RGB", (10, 10), "blue").save(image)
        self.stack.enter_context(patch.object(
            server, "scan_library", lambda: {"items": [{"path": str(image)}], "folders": []}))
        result = server.gdm_generate_poster({"source": "library", "path": str(image)})
        self.assertEqual(result["source"], str(image))
        with self.assertRaises(server.AppError):
            server.gdm_generate_poster({"source": "library", "path": str(self.work / "other.png")})
        with self.assertRaises(server.AppError):
            server.gdm_generate_poster({"source": "unknown"})

    def test_generate_without_source_raises(self):
        self.stack.enter_context(patch.object(
            server, "live_wallpaper_state", lambda: {"current": {}}))
        self.stack.enter_context(patch.object(
            server, "wallpaper_state", lambda: {"current": {}}))
        with self.assertRaises(server.AppError):
            server.gdm_generate_poster({})

    def test_explicit_video_does_not_fall_back_to_wallpaper(self):
        image = self.work / "wallpaper.png"
        from PIL import Image
        Image.new("RGB", (8, 8)).save(image)
        self.stack.enter_context(patch.object(server, "live_wallpaper_state", lambda: {"current": {}}))
        self.stack.enter_context(patch.object(
            server, "wallpaper_state", lambda: {"current": {"preview_path": str(image)}}))
        with self.assertRaises(server.AppError):
            server.gdm_generate_poster({"source": "video"})

    def test_gdm_state_reports_no_video_support(self):
        state = server.gdm_state()
        self.assertFalse(state["supports_video"])
        self.assertIn("poster_path", state)
        self.assertTrue(state["requires_admin"])

    def test_install_uses_polkit_without_executing_root_in_tests(self):
        server.GDM_POSTER.write_bytes(b"jpeg")
        snippet = server._gdm_write_snippet(server.GDM_SYSTEM_POSTER.as_uri())
        snippet.write_text(snippet.read_text() + "[other]\nkey='value'\n")
        with self.assertRaisesRegex(server.AppError, "desatualizado"):
            server.gdm_install()
        server._gdm_write_snippet(server.GDM_SYSTEM_POSTER.as_uri())
        with patch.object(server.shutil, "which", return_value="/usr/bin/pkexec"), \
             patch.object(server.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            result = server.gdm_install()
        self.assertTrue(result["ok"])
        args = next(call.args[0] for call in run.call_args_list
                    if call.args[0][0] == "/usr/bin/pkexec")
        self.assertEqual(args[:3], ["/usr/bin/pkexec", "/bin/sh", "-c"])
        self.assertEqual(args[5], str(server.GDM_POSTER))
        self.assertEqual(args[6], str(server.GDM_SYSTEM_POSTER))
        self.assertEqual(args[7], str(self.work / "state/gdm" / server.GDM_SNIPPET_NAME))
        self.assertIn('"$1" "$2"', args[3])

    def test_install_requires_preparation_and_reports_denial(self):
        with self.assertRaises(server.AppError):
            server.gdm_install()
        server.GDM_POSTER.write_bytes(b"jpeg")
        server._gdm_write_snippet(server.GDM_SYSTEM_POSTER.as_uri())
        with patch.object(server.shutil, "which", return_value="/usr/bin/pkexec"), \
             patch.object(server.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 127, "", "Not authorized")):
            with self.assertRaisesRegex(server.AppError, "polkit"):
                server.gdm_install()


if __name__ == "__main__":
    unittest.main()
