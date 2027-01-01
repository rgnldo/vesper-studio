import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class RotationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.xml = self.root / "rotation.xml"
        self.images = [self.root / f"Test {i}.jpg" for i in range(3)]
        for image in self.images:
            image.write_bytes(b"image")
        self.items = [{"file": str(f), "duration": 3600} for f in self.images]
        self.env = dict(os.environ, GSETTINGS_BACKEND="keyfile", XDG_CONFIG_HOME=str(self.root),
                        XDG_CACHE_HOME=str(self.root), HOME=str(self.root))
        for key, value in dict(ROTATION_XML=self.xml, CONFIG_HOME=self.root,
                               ALLOWED_IMAGE_ROOTS=[self.root], DRY_RUN=False).items():
            mock = patch.object(server, key, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_xml_hour(self):
        for seconds, index in [(3590, 0), (3610, 1), (7210, 2), (10810, 0)]:
            with patch.object(server, "datetime", wraps=datetime) as clock:
                clock.now.return_value = datetime.now() - timedelta(seconds=seconds)
                server.write_rotation_xml(self.items, 0)
            parsed = server.parse_rotation_xml(self.xml)
            self.assertEqual(parsed["total_seconds"], 10800)
            self.assertEqual(server.rotation_active_index(parsed), index)
            if shutil.which("gjs") and subprocess.run(
                    ["gjs", "-c", "void imports.gi.GnomeBG"], capture_output=True).returncode == 0:
                output = subprocess.check_output(["gjs", "-c", """
                    const a = imports.gi.GnomeBG.BGSlideShow.new(ARGV[0]);
                    a.load(); print(a.get_current_slide(1920,1080)[3]);
                """, str(self.xml)], text=True)
                self.assertEqual(output.strip(), str(self.images[index]))

    def test_login_switch_back_to_interval(self):
        with patch.object(server, "build_state", return_value={}), \
             patch.object(server, "shell_enabled_extensions", return_value=[]), \
             patch.object(server, "gsettings_get_string", return_value=self.xml.as_uri()), \
             patch.object(server, "set_background_uris") as apply:
            server.save_rotation({"items": self.items, "duration": 3600, "login": True})
            apply.assert_called_with(self.images[0].as_uri(), "zoom")
            server.configure_login("videos", True)
            desktop = (self.root / "autostart/vesper-studio-rotation.desktop").read_text()
            self.assertIn('Exec=gjs "', desktop)
            self.assertNotIn("sh -c", desktop)
            helper = (self.root / "vesper-studio/login.js").read_text()
            self.assertIn("GLib.usleep(1200000)", helper)
            server.save_rotation({"items": self.items, "duration": 3600, "login": False})
            apply.assert_called_with(self.xml.as_uri(), "zoom")
            self.assertEqual(server.login_rotation(), {"videos": True})
            server.configure_login("videos", False)
            self.assertFalse((self.root / "autostart/vesper-studio-rotation.desktop").exists())

    @unittest.skipUnless(shutil.which("gjs"), "GJS required")
    def test_video_restart_pause_and_hour(self):
        for name in ["a.mp4", "b.mp4", "c.mp4", "c.tmp.mp4"]:
            (self.root / name).write_bytes(b"video")
        renderer = server.LIVECORE_BUNDLE_DIR / "renderer/renderer.js"
        subprocess.run(["gjs", "-c", """
            const {GLib, Gio} = imports.gi;
            const src = new TextDecoder().decode(GLib.file_get_contents(ARGV[0])[1]);
            const methods = src.slice(src.indexOf('    setAutoWallpaper() {'), src.indexOf('    get isPlaying()'));
            const dir = ARGV[1];
            let now = 0, delay, callback, video = dir+'/a.mp4';
            const clock = Object.create(GLib);
            clock.timeout_add_seconds = (_, seconds, fn) => { delay=seconds; callback=fn; return 1; };
            clock.source_remove = () => {};
            const settings = {get_string:()=>video, set_string:(_,v)=>video=v};
            const make = new Function('GLib','Gio','extSettings','Date','changeWallpaperDirectoryPath',`
                let changeWallpaperTimerId=null, changeWallpaperInterval=60, changeWallpaper=true, changeWallpaperMode=0;
                return new class { ${methods} };
            `);
            const create = () => make(clock, Gio, settings, {now:()=>now}, dir);
            let player = create(); player.setAutoWallpaper();
            if (delay !== 3600) throw Error('hour');
            now=3500000; player=create(); player.setAutoWallpaper();
            if (delay !== 100) throw Error('restart');
            now=3600000; callback();
            if (video !== dir+'/a.mp4') throw Error('paused');
            player.playing=true; player.setAutoWallpaper();
            if (delay !== 1) throw Error('overdue');
            callback();
            if (video !== dir+'/b.mp4' || delay !== 3600) throw Error('resume');
            now=7200000; callback();
            if (video !== dir+'/c.mp4') throw Error('next hour');
        """, str(renderer), str(self.root)], env=self.env, check=True)
