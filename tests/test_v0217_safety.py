"""Regressões da v0.2.17: trocas atômicas, limites, estado e segurança HTTP."""
import io
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import authorial_themes  # noqa: E402
import server  # noqa: E402


class SwapDirectoryTests(unittest.TestCase):
    def test_failed_copy_keeps_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "dest"
            target.mkdir()
            (target / "keep.txt").write_text("original", encoding="utf-8")
            with patch.object(server.shutil, "copytree", side_effect=OSError("disco cheio")):
                with self.assertRaises(OSError):
                    server.copy_directory_atomically(root / "nada", target)
            self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "original")
            self.assertEqual([p.name for p in root.iterdir()], ["dest"])

    def test_swap_rolls_back_when_rename_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, staging = root / "dest", root / "new"
            target.mkdir()
            staging.mkdir()
            (target / "a").write_text("old", encoding="utf-8")
            real_rename = Path.rename

            def rename(self, dest):
                if self == staging:
                    raise OSError("falhou")
                return real_rename(self, dest)

            with patch.object(Path, "rename", rename):
                with self.assertRaises(OSError):
                    server.swap_directory(staging, target)
            self.assertEqual((target / "a").read_text(encoding="utf-8"), "old")

    def test_refuses_symlink_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "real").mkdir()
            (root / "link").symlink_to(root / "real")
            (root / "new").mkdir()
            with self.assertRaises(OSError):
                server.swap_directory(root / "new", root / "link")


class AuthorialMarkerTests(unittest.TestCase):
    def setUp(self):
        # O CI não tem GNOME Shell: usa um CSS mínimo no lugar do gresource.
        stock = patch.object(authorial_themes, "stock_shell_css",
                             return_value="#panel { background-color: #000000; }\n")
        stock.start()
        self.addCleanup(stock.stop)

    def test_does_not_replace_foreign_theme(self):
        theme_id = authorial_themes.catalog_state()[0]["id"]
        with tempfile.TemporaryDirectory() as tmp:
            info = authorial_themes.generate_theme(theme_id, install_dir=tmp)
            target = Path(info["path"])
            (target / "vesper-theme.json").unlink()
            (target / "user.css").write_text("/* meu */", encoding="utf-8")
            with self.assertRaises(authorial_themes.AuthorialThemeError):
                authorial_themes.generate_theme(theme_id, install_dir=tmp)
            self.assertTrue((target / "user.css").is_file())
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), [target.name])

    def test_regenerates_own_theme(self):
        theme_id = authorial_themes.catalog_state()[0]["id"]
        with tempfile.TemporaryDirectory() as tmp:
            first = authorial_themes.generate_theme(theme_id, install_dir=tmp)
            second = authorial_themes.generate_theme(theme_id, install_dir=tmp)
            self.assertEqual(first["path"], second["path"])
            self.assertTrue((Path(second["path"]) / "vesper-theme.json").is_file())
            self.assertEqual(len(list(Path(tmp).iterdir())), 1)


class FeedLimitTests(unittest.TestCase):
    def test_feed_uses_catalog_unpack_limits(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as bundle:
            bundle.writestr("../fora.txt", "x")
        response = Mock()
        response.read = Mock(side_effect=[data.getvalue(), b""])
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        item = next(entry for entry in server.THEME_ICON_FEED if entry.get("repo"))
        release = {"tag_name": "v1", "assets": [{"name": item.get("asset_prefix", "") + "x.zip",
                                                  "browser_download_url": "https://example.invalid/x.zip"}]}
        with patch.object(server, "shell_version_info", return_value={"major": None}), \
             patch.object(server, "github_latest_release", return_value=release), \
             patch.object(server.urllib.request, "urlopen", return_value=response):
            with self.assertRaises(server.AppError) as ctx:
                server.theme_feed_install({"id": item["id"]})
        self.assertIn("recusado", str(ctx.exception))


class StateTests(unittest.TestCase):
    def test_extension_error_state_is_not_loaded(self):
        self.assertTrue(server.extension_info_failed("x\n  Estado: ERROR\n"))
        self.assertTrue(server.extension_info_failed("  State: OUT OF DATE"))
        self.assertFalse(server.extension_info_failed("  State: ACTIVE\n  Habilitada: Sim"))

    def test_snapshot_reads_each_schema_once(self):
        output = "org.test a 'um'\norg.test b true\norg.test.child c 1\n"
        with patch.object(server, "run_cmd", return_value=Mock(returncode=0, stdout=output)) as cmd:
            with server.gsettings_snapshot():
                self.assertEqual(server.gsettings_get_string("org.test", "a"), "um")
                self.assertTrue(server.gsettings_get_bool("org.test", "b"))
            self.assertEqual(cmd.call_count, 1)
            self.assertEqual(cmd.call_args.args[0], ["gsettings", "list-recursively", "org.test"])
            # Fora do snapshot cada leitura volta a consultar o GNOME.
            server.gsettings_get_raw("org.test", "a")
            self.assertEqual(cmd.call_args.args[0], ["gsettings", "get", "org.test", "a"])

    def test_watchdog_skips_repair_while_user_action_runs(self):
        held = threading.Event()
        release = threading.Event()

        def hold():
            with server.MUTATION_LOCK:
                held.set()
                release.wait(5)

        thread = threading.Thread(target=hold)
        thread.start()
        held.wait(5)
        try:
            acquired = server.MUTATION_LOCK.acquire(blocking=False)
            self.assertFalse(acquired)
        finally:
            release.set()
            thread.join()

    def test_failed_live_apply_is_rolled_back(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "v.mp4"
            video.write_bytes(b"0")
            with patch.object(server, "hanabi_installed", return_value=True), \
                 patch.object(server, "hanabi_schema_available", return_value=True), \
                 patch.object(server, "hanabi_loaded_by_shell", return_value=True), \
                 patch.object(server, "livecore_script_stale", return_value=False), \
                 patch.object(server, "safe_video_file", return_value=video), \
                 patch.object(server, "livecore_ensure_installed"), \
                 patch.object(server, "gsettings_get_string", return_value="/antigo.mp4"), \
                 patch.object(server, "gsettings_set_string", side_effect=lambda *a: calls.append(a)), \
                 patch.object(server, "shell_enabled_extensions", return_value=[]), \
                 patch.object(server, "run_cmd", side_effect=lambda args, **k: calls.append(tuple(args))), \
                 patch.object(server, "hanabi_wait_for_renderer", return_value=False), \
                 patch.object(server, "hanabi_restart_renderer", return_value=False):
                with self.assertRaises(server.AppError) as ctx:
                    server.apply_live_wallpaper({"action": "apply", "video_path": str(video)})
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(calls[-2], (server.HANABI_SCHEMA, "video-path", "/antigo.mp4"))
        self.assertEqual(calls[-1], ("gnome-extensions", "disable", server.HANABI_UUID))


class LiveCoreLockScreenTests(unittest.TestCase):
    def test_lock_screen_detection_covers_blur_container(self):
        source = (ROOT / "app/live-core/live-core@vesper-studio/extension.js").read_text(encoding="utf-8")
        self.assertIn("function isLockScreenContainer(actor)", source)
        self.assertIn('name.startsWith("screen-shield-background")', source)
        self.assertIn("isLockScreenContainer(this._container)", source)
        self.assertIn("isLockScreenContainer(this.metaBackgroundGroup)", source)


if __name__ == "__main__":
    unittest.main()
