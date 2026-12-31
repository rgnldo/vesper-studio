import importlib.util
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("vesper_launcher", ROOT / "packaging/launcher.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
sys.path.insert(0, str(ROOT / "app"))
import server


class PackagingTests(unittest.TestCase):
    def test_ca_bundle_uses_host_store_without_overriding_user_settings(self):
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(launcher.Path, "is_file", autospec=True, side_effect=lambda path: str(path) == "/etc/ssl/certs/ca-certificates.crt"):
            launcher.configure_ca_bundle()
            self.assertEqual(os.environ["SSL_CERT_FILE"], "/etc/ssl/certs/ca-certificates.crt")
        with patch.dict(os.environ, {"SSL_CERT_FILE": "/custom/ca.pem"}, clear=True):
            launcher.configure_ca_bundle()
            self.assertEqual(os.environ["SSL_CERT_FILE"], "/custom/ca.pem")
        with patch.dict(os.environ, {"SSL_CERT_DIR": "/custom/certs"}, clear=True):
            launcher.configure_ca_bundle()
            self.assertNotIn("SSL_CERT_FILE", os.environ)

    def test_identity_is_consistent(self):
        extension = ROOT / "app/live-core" / server.HANABI_UUID
        metadata = json.loads((extension / "metadata.json").read_text())
        self.assertEqual(metadata["uuid"], server.HANABI_UUID)
        self.assertEqual(metadata["settings-schema"], server.HANABI_SCHEMA)
        self.assertTrue((extension / f"{server.HANABI_SCHEMA}.gschema.xml").exists())
        self.assertEqual(server.APP_ID, launcher.APP_ID)

    def test_corrupt_or_invalid_state_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state"
            for data in ("oops", "[]", '{"port":22}', '{"port":"8765"}'):
                path.write_text(data)
                self.assertEqual(launcher.read_state(path), {})
            path.write_text('{"port":8765,"pid":42,"start":"12345"}')
            self.assertEqual(launcher.read_state(path)["port"], 8765)
            path.write_text('{"port":8765,"pid":42,"start":"not-a-number"}')
            self.assertEqual(launcher.read_state(path), {})
            path.write_text('{"port":8765,"pid":42}')
            self.assertEqual(launcher.read_state(path), {})

    def test_stop_does_not_signal_invalid_pid(self):
        with patch.object(launcher.os, "kill") as kill:
            for pid in (0, 1, -1, "2", None):
                with self.assertRaises(RuntimeError):
                    launcher.stop({"pid": pid, "start": "0"})
            kill.assert_not_called()

    def test_stop_does_not_signal_reused_or_foreign_identity(self):
        with patch.object(launcher.os, "kill") as kill:
            with self.assertRaises(RuntimeError):
                launcher.stop({"pid": launcher.os.getpid(), "start": "1"})
            kill.assert_not_called()

    def test_port_from_log_prefers_healthy_recent_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "server.log"
            log.write_text(
                "Vesper 0.1.2 em http://127.0.0.1:8765\n"
                "http://127.0.0.1:1\n"
                "http://127.0.0.1:notaport\n"
                "Vesper 0.1.3 em http://127.0.0.1:12345\n"
            )
            with patch.object(launcher, "health", side_effect=lambda port: port == 12345):
                self.assertEqual(launcher.port_from_log(log), 12345)
            with patch.object(launcher, "health", return_value=False):
                self.assertIsNone(launcher.port_from_log(log))
            self.assertIsNone(launcher.port_from_log(Path(directory) / "missing.log"))

    def test_version_tuple_compares_semantically(self):
        self.assertGreater(launcher.version_tuple("0.1.10"), launcher.version_tuple("0.1.9"))
        self.assertGreater(launcher.version_tuple("v0.2.0"), launcher.version_tuple("0.1.3"))
        self.assertEqual(launcher.version_tuple("0.1.3"), launcher.version_tuple("0.1.3"))
        self.assertEqual(launcher.version_tuple("sem-numeros"), ())

    def test_parse_checksum_accepts_only_matching_digests(self):
        digest = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        text = (f"{digest}  Vesper-0.1.4-x86_64.AppImage\n"
                f"deadbeef *Vesper-0.1.4-x86_64.AppImage\n"
                f"{digest}  Outro.Arquivo\n")
        self.assertEqual(launcher.parse_checksum(text, "Vesper-0.1.4-x86_64.AppImage"), digest)
        self.assertIsNone(launcher.parse_checksum(text, "Vesper-0.1.5-x86_64.AppImage"))

    def test_update_refuses_outside_appimage_and_equal_version(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "Vesper"
            fake.write_bytes(b"x")
            release = {"tag_name": "v0.1.4", "assets": []}
            with patch.dict(launcher.os.environ, {"APPIMAGE": str(fake)}), \
                 patch.object(launcher, "fetch_release", return_value=release):
                message = launcher.update_from_github(fake, "0.1.4", "rgnldo/vesper-studio")
                self.assertIn("mais recente", message)
            with patch.dict(launcher.os.environ, {"APPIMAGE": "/caminho/inexistente"}):
                with self.assertRaisesRegex(RuntimeError, "AppImage"):
                    launcher.update_from_github(fake, "0.1.2", "rgnldo/vesper-studio")

    def test_update_replaces_file_and_verifies_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "Vesper"
            fake.write_bytes(b"old")
            payload = b"new-appimage-bytes"
            digest = hashlib.sha256(payload).hexdigest()
            release = {
                "tag_name": "v0.1.5", "assets": [
                    {"name": "Vesper-0.1.5-x86_64.AppImage", "browser_download_url": "https://x/appimage"},
                    {"name": "Vesper-0.1.5-x86_64.AppImage.sha256", "browser_download_url": "https://x/appimage.sha256"},
                ],
            }
            def fake_download(url, destination):
                if url.endswith(".sha256"):
                    destination.write_text(f"{digest}  Vesper-0.1.5-x86_64.AppImage\n")
                else:
                    destination.write_bytes(payload)
            with patch.dict(launcher.os.environ, {"APPIMAGE": str(fake)}), \
                 patch.object(launcher, "fetch_release", return_value=release), \
                 patch.object(launcher, "download", side_effect=fake_download):
                message = launcher.update_from_github(fake, "0.1.4", "rgnldo/vesper-studio")
                self.assertIn("0.1.5", message)
            self.assertEqual(fake.read_bytes(), payload)
            self.assertTrue(os.access(fake, os.X_OK))

    def test_resource_paths_exist(self):
        self.assertTrue(server.STATIC_DIR.is_dir())
        self.assertTrue(server.LIVECORE_BUNDLE_DIR.is_dir())

    def test_appimage_bundles_hicolor_icons_for_appmanager_export(self):
        # O AppManager só exporta para ~/.local/share/icons/hicolor os ícones
        # do AppDir em usr/share/icons; o atalho Icon=vesper-studio depende disso.
        desktop = (ROOT / "packaging/vesper-studio.desktop").read_text()
        self.assertIn("Icon=vesper-studio", desktop)
        script = (ROOT / "build.sh").read_text()
        self.assertIn("usr/share/icons/hicolor", script)
        self.assertIn("scalable/apps/vesper-studio.svg", script)
        self.assertIn("src-tauri", script)
        self.assertTrue((ROOT / "app/static/icon.svg").is_file())
        for size in (48, 64, 128, 256, 512):
            self.assertTrue((ROOT / f"app/static/icons/icon-{size}.png").is_file())
        uninstaller = (ROOT / "bin/vesper-studio-uninstall").read_text()
        self.assertIn('for png_size in 48 64 128 256 512', uninstaller)

    def test_installer_desktop_uses_theme_icon_name(self):
        installer = (ROOT / "install.sh").read_text()
        self.assertIn("Icon=$APP_ID", installer)
        self.assertNotIn("Icon=$ICON_FILE", installer)
        self.assertIn("gtk4-update-icon-cache", installer)

    def test_no_previous_application_ids_in_runtime(self):
        for path in (ROOT / "app").rglob("*"):
            if path.suffix in (".js", ".py", ".json", ".xml", ".html"):
                self.assertNotIn("bluefin-live-studio", path.read_text(), str(path))


if __name__ == "__main__":
    unittest.main()
