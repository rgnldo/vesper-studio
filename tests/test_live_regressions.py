"""No real GNOME writes, processes or user media are used by these tests."""
from contextlib import ExitStack
from pathlib import Path
import sys
import hashlib
import os
import shutil
import subprocess
import tempfile
from unittest.mock import Mock
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class LiveRegressionTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_live_background_refresh_notifies_shared_consumers_once(self):
        source = (server.LIVECORE_BUNDLE_DIR / "extension.js").read_text()
        method = source[source.index("  reloadBackgrounds() {"):source.index("  reloadLockScreenBackgrounds() {")]
        subprocess.run(["node", "-e", """
            const assert = require("node:assert/strict");
            const logger3 = {debug(){}}, Meta2 = {LaterType:{}}, GLib3 = {};
            global.compositor = {get_laters: () => ({add: (_, f) => f()})};
            let changed = 0, fallback = 0;
            const bg = {_emitChangedSignal(){changed++}};
            const manager = {backgroundActor:{content:{background:bg}}};
            const Main2 = {layoutManager:{_bgManagers:[manager, manager],
                _updateBackgrounds(){fallback++}}};
            const override = {""" + method + """};
            override.reloadBackgrounds();
            assert.deepEqual([changed, fallback], [1, 0]);
            delete bg._emitChangedSignal;
            override.reloadBackgrounds();
            assert.deepEqual([changed, fallback], [1, 1]);
        """], check=True)

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for name, value in (
            ("hanabi_installed", True), ("hanabi_schema_available", True),
            ("_gnome_shell_start_time", None),
            ("hanabi_loaded_by_shell", False), ("shell_enabled_extensions", []),
            ("build_state", {}), ("gsettings_get_bool", False),
            ("gsettings_get_string", ""), ("hanabi_renderer_pids", []),
        ):
            self.stack.enter_context(patch.object(server, name, return_value=value))
        self.write = self.stack.enter_context(patch.object(server, "gsettings_set_variant"))
        self.write_string = self.stack.enter_context(patch.object(server, "gsettings_set_string"))
        self.command = self.stack.enter_context(patch.object(server, "run_cmd"))

    def test_static_selection_stops_video_only_after_success(self):
        with patch.object(server, "shell_enabled_extensions", return_value=[server.HANABI_UUID]), \
             patch.object(server, "safe_image_file", return_value=Path("/test.jpg")), \
             patch.object(server, "configure_login") as login, \
             patch.object(server, "set_background_uris") as apply:
            apply.side_effect = server.AppError("Falha")
            with self.assertRaises(server.AppError):
                server.apply_single_wallpaper({"path": "/test.jpg"})
            self.command.assert_not_called()
            apply.side_effect = None
            server.apply_single_wallpaper({"path": "/test.jpg"})
            login.assert_called_once_with("images", None)
            self.command.assert_called_once_with(["gnome-extensions", "disable", server.HANABI_UUID])
            self.write_string.assert_not_called()

    def test_video_activation_preserves_static_selection(self):
        with patch.object(server, "hanabi_loaded_by_shell", return_value=True), \
             patch.object(server, "safe_video_file", return_value=Path("/mock.mp4")), \
             patch.object(server, "livecore_ensure_installed"), \
             patch.object(server, "hanabi_wait_for_renderer", return_value=True), \
             patch.object(server, "configure_login") as login:
            server.apply_live_wallpaper({"action": "apply", "video_path": "/mock.mp4"})
            self.write_string.assert_called_once_with(server.HANABI_SCHEMA, "video-path", "/mock.mp4")
            login.assert_not_called()

    def test_watchdog_idle_and_blank(self):
        for extensions in ([], [server.HANABI_UUID]):
            stop = Mock()
            stop.wait.side_effect = [False, False, False, True]
            with patch.object(server, "shell_enabled_extensions", return_value=extensions), \
                 patch.object(server, "hanabi_renderer_health", return_value={
                     "active": True, "renderer_processes": 0}) as health, \
                 patch.object(server, "greeter_or_screen_saver_active", return_value=True), \
                 patch.object(server, "hanabi_restart_renderer") as restart:
                server.live_watchdog_loop(stop)
                self.assertEqual(health.called, bool(extensions))
                restart.assert_not_called()
                stop.wait.assert_called_with(server.WATCHDOG_IDLE_INTERVAL)

    def test_extension_normalizes_window_actor_for_overview_filter(self):
        source = (server.LIVECORE_BUNDLE_DIR / "extension.js").read_text(encoding="utf-8")
        self.assertIn("function isRendererWindow(window)", source)
        self.assertIn("window.get_meta_window()", source)
        self.assertNotIn("actor.meta_window?.title?.includes(APPLICATION_ID)", source)
        self.assertNotIn("window.title?.includes(APPLICATION_ID)", source)
        self.assertIn("(actor) => !isRendererWindow(actor)", source)
        self.assertIn("isRendererWindow(window) ? false", source.replace("const isRenderer = isRendererWindow(window);\n          return isRenderer ? false", "isRendererWindow(window) ? false"))

    def test_overrides_follow_shell_extension_order_before_startup_delay(self):
        source = (server.LIVECORE_BUNDLE_DIR / "extension.js").read_text()
        startup = source.split("this.shellOverride = new GnomeShellOverride", 1)[1]
        self.assertLess(startup.index("this.shellOverride.enable()"), startup.index("startup-delay"))
        self.assertEqual(source.count("this.shellOverride.enable()"), 1)
        self.assertNotIn('layoutManager.emit("monitors-changed")', source)

    def test_livecore_upgrade_preserves_custom_and_backs_up_known(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(server, "HANABI_DIR", Path(tmp)), \
             patch.object(server, "STATE_DIR", Path(tmp)), \
             patch.object(server, "DRY_RUN", False):
            script = Path(tmp) / "extension.js"
            script.write_bytes(b"previous")
            self.assertFalse(server.livecore_update_script())
            digest = hashlib.sha256(b"previous").hexdigest()
            with patch.object(server, "LIVECORE_PREVIOUS", {digest}):
                self.assertTrue(server.livecore_update_script())
                self.assertFalse(server.livecore_update_script())
            self.assertEqual((Path(tmp) / "backups" / digest / "extension.js").read_bytes(), b"previous")
            self.assertEqual(script.read_bytes(), (server.LIVECORE_BUNDLE_DIR / "extension.js").read_bytes())

    def test_empty_directory_with_rotation_disabled_is_allowed(self):
        server.apply_live_wallpaper({
            "action": "settings", "change_wallpaper": False,
            "change_wallpaper_directory": "", "volume": 20,
        })
        self.write.assert_any_call(server.HANABI_SCHEMA, "change-wallpaper-directory-path", "")
        self.write.assert_any_call(server.HANABI_SCHEMA, "volume", 20)

    def test_empty_directory_with_rotation_enabled_is_rejected_before_writes(self):
        with self.assertRaisesRegex(server.AppError, "Escolha uma pasta"):
            server.apply_live_wallpaper({
                "action": "settings", "change_wallpaper": True,
                "change_wallpaper_directory": "",
            })
        self.write.assert_not_called()

    def test_enabling_without_saved_directory_is_rejected(self):
        with self.assertRaisesRegex(server.AppError, "Escolha uma pasta"):
            server.apply_live_wallpaper({"action": "settings", "change_wallpaper": True})
        self.write.assert_not_called()

    def test_first_session_health_reports_relogin_not_decoder_failure(self):
        result = server.hanabi_renderer_health()
        self.assertEqual(result["status"], "needs_relogin")
        self.assertTrue(result["needs_relogin"])
        self.assertFalse(result["active"])
        self.assertEqual(result["renderer_processes"], 0)

    def test_missing_current_video_is_inactive_and_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "apagado.mp4")
            with patch.object(server, "gsettings_get_string",
                              side_effect=lambda schema, key: missing if key == "video-path" else ""), \
                 patch.object(server, "hanabi_loaded_by_shell", return_value=True), \
                 patch.object(server, "shell_enabled_extensions", return_value=[server.HANABI_UUID]):
                state = server.live_wallpaper_state()
                health = server.hanabi_renderer_health()
        self.assertFalse(state["active"])
        self.assertEqual(state["current"]["video_path"], "")
        self.assertTrue(state["current"]["video_missing"])
        self.assertFalse(health["active"])
        self.assertTrue(health["video_missing"])
        self.assertEqual(health["status"], "inactive")

    def test_apply_requires_relogin_without_writing_video_or_enabling(self):
        with self.assertRaises(server.AppError) as error:
            server.apply_live_wallpaper({"action": "apply", "video_path": "/unused.mp4"})
        self.assertEqual(error.exception.status, 409)
        self.write_string.assert_not_called()
        self.command.assert_not_called()

    def test_failed_recovery_is_not_reported_as_success(self):
        with patch.object(server, "hanabi_loaded_by_shell", return_value=True), \
             patch.object(server, "safe_video_file", return_value=Path("/mock.mp4")), \
             patch.object(server, "livecore_ensure_installed"), \
             patch.object(server, "hanabi_wait_for_renderer", return_value=False), \
             patch.object(server, "hanabi_restart_renderer", return_value=False):
            with self.assertRaises(server.AppError) as error:
                server.apply_live_wallpaper({"action": "apply", "video_path": "/mock.mp4"})
        self.assertEqual(error.exception.status, 503)

    def test_updated_extension_script_requires_new_shell_session(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(server, "HANABI_DIR", Path(tmp)), \
             patch.object(server, "_gnome_shell_start_time", return_value=1000.0):
            script = Path(tmp) / "extension.js"
            script.write_text("// js", encoding="utf-8")
            os.utime(script, (2000.0, 2000.0))
            self.assertTrue(server.livecore_script_stale())
            os.utime(script, (500.0, 500.0))
            self.assertFalse(server.livecore_script_stale())

    def test_stale_script_marks_extension_needs_relogin(self):
        with patch.object(server, "hanabi_loaded_by_shell", return_value=True), \
             patch.object(server, "livecore_script_stale", return_value=True):
            state = server.live_wallpaper_state()
            health = server.hanabi_renderer_health()
        self.assertTrue(state["extension"]["needs_relogin"])
        self.assertTrue(state["extension"]["script_stale"])
        self.assertEqual(health["status"], "needs_relogin")
        self.assertTrue(health["needs_relogin"])
        self.assertTrue(health["script_stale"])

    def test_apply_blocked_while_loaded_script_is_stale(self):
        with patch.object(server, "hanabi_loaded_by_shell", return_value=True), \
             patch.object(server, "livecore_script_stale", return_value=True):
            with self.assertRaises(server.AppError) as error:
                server.apply_live_wallpaper({"action": "apply", "video_path": "/mock.mp4"})
        self.assertEqual(error.exception.status, 409)
        self.assertIn("Blur my Shell", str(error.exception))
        self.write_string.assert_not_called()

    def test_json_errors_record_reason_without_query_or_request_body(self):
        from unittest.mock import Mock
        handler = Mock()
        handler.command = "POST"
        handler.path = "/api/live-wallpaper?secret=do-not-log"
        server.StudioHandler._send_json(handler, {"error": "Relogin necessário"}, 409)
        args = handler.log_message.call_args.args
        self.assertEqual(args[3], "/api/live-wallpaper")
        self.assertNotIn("do-not-log", str(args))
        self.assertIn("Relogin necessário", str(args))


if __name__ == "__main__":
    unittest.main()
