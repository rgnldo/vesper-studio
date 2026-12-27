import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class LibraryConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / ".config/vesper-studio/library.json"
        self.live = self.home / "Imagens/Live-Wallpapers"
        self.static = self.home / "Imagens/Wallpapers"
        self.live.mkdir(parents=True)
        self.static.mkdir(parents=True)
        for name, value in (
            ("HOME", self.home), ("LIBRARY_CONFIG_FILE", self.config),
        ):
            p = patch.object(server, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(server, "build_state", return_value={})
        p.start()
        self.addCleanup(p.stop)

    def write_config(self, data):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(json.dumps(data))

    def test_defaults_only_include_existing_dedicated_folders(self):
        result = server.library_config_defaults()
        self.assertEqual(result["live_folders"], [str(self.live)])
        self.assertEqual(result["static_folders"], [str(self.static)])
        self.assertNotIn(str(self.home / "Imagens"), result["live_folders"])

    def test_save_live_is_not_blocked_by_missing_pictures(self):
        server.save_library_config({"live_folders": [str(self.live)]})
        saved = json.loads(self.config.read_text())
        self.assertEqual(saved["live_folders"], [str(self.live)])
        self.assertNotIn(str(self.home / "Pictures"), saved["static_folders"])

    def test_live_update_preserves_static_selection(self):
        self.write_config({"static_folders": [str(self.static)], "live_folders": []})
        server.save_library_config({"live_folders": [str(self.live)]})
        self.assertEqual(server.read_library_config()["static_folders"], [str(self.static)])

    def test_explicit_empty_library_stays_empty(self):
        server.save_library_config({"live_folders": []})
        self.assertEqual(server.read_library_config()["live_folders"], [])
        self.assertEqual(server.scan_videos(), [])

    def test_missing_saved_directory_does_not_broaden_scan(self):
        self.write_config({"live_folders": [str(self.home / "removed")]})
        self.assertEqual(server.read_library_config()["live_folders"], [])

    def test_invalid_update_does_not_replace_existing_config(self):
        server.save_library_config({"live_folders": [str(self.live)]})
        before = self.config.read_bytes()
        with self.assertRaises(server.AppError):
            server.save_library_config({"live_folders": [str(self.home / "missing")]})
        self.assertEqual(self.config.read_bytes(), before)

    def test_deduplicate_canonical_paths(self):
        server.save_library_config({"live_folders": [str(self.live), str(self.live / ".")]})
        self.assertEqual(server.read_library_config()["live_folders"], [str(self.live)])

    def test_scan_excludes_personal_video_outside_selected_root(self):
        personal = self.home / "Imagens/Envios"
        personal.mkdir()
        (personal / "personal.mp4").write_bytes(b"test fixture, not a real video")
        (self.live / "wallpaper.mp4").write_bytes(b"test fixture, not a real video")
        server.save_library_config({"live_folders": [str(self.live)]})
        self.assertEqual([v["name"] for v in server.scan_videos()], ["wallpaper.mp4"])


if __name__ == "__main__":
    unittest.main()
