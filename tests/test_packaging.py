import importlib.util
import json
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

    def test_resource_paths_exist(self):
        self.assertTrue(server.STATIC_DIR.is_dir())
        self.assertTrue(server.LIVECORE_BUNDLE_DIR.is_dir())

    def test_no_previous_application_ids_in_runtime(self):
        for path in (ROOT / "app").rglob("*"):
            if path.suffix in (".js", ".py", ".json", ".xml", ".html"):
                self.assertNotIn("bluefin-live-studio", path.read_text(), str(path))


if __name__ == "__main__":
    unittest.main()
