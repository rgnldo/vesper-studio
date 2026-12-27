"""Exercise the packaged runtime with isolated HOME/XDG and no GNOME writes."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request


def main():
    image = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="vesper-smoke-") as directory:
        env = os.environ.copy()
        env.update(HOME=directory, VESPER_STUDIO_DRY_RUN="1",
                   VESPER_STUDIO_NO_BROWSER="1", APPIMAGE_EXTRACT_AND_RUN="1")
        for name, suffix in (("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"),
                             ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache")):
            env[name] = str(Path(directory) / suffix)

        def run(*args, check=True):
            return subprocess.run([image, *args], env=env, check=check, text=True,
                                  capture_output=True, timeout=60)

        assert "Vesper" in run("--version").stdout
        try:
            url = run("--serve").stdout.strip().splitlines()[-1]
            assert url.startswith("http://127.0.0.1:")
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(url + "/api/health", timeout=5) as response:
                assert json.load(response)["app"] == "vesper-studio"
            with opener.open(url, timeout=5) as response:
                html = response.read().decode()
                assert "Vesper" in html
            token = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
            selected = Path(directory) / "selected-live"
            selected.mkdir()
            request = urllib.request.Request(
                url + "/api/wallpaper/library-config",
                data=json.dumps({"live_folders": [str(selected)]}).encode(),
                headers={"Content-Type": "application/json", "X-CSRF-Token": token,
                         "Origin": url},
            )
            with opener.open(request, timeout=30) as response:
                data = json.load(response)
                assert data["state"]["library_config"]["live_folders"] == [str(selected)]
            saved = Path(env["XDG_CONFIG_HOME"]) / "vesper-studio/library.json"
            assert json.loads(saved.read_text())["live_folders"] == [str(selected)]
            with opener.open(url + "/static/app.js", timeout=5) as response:
                assert response.status == 200
            assert json.loads(run("--status").stdout)["ok"]
            assert run("--serve").stdout.strip().splitlines()[-1] == url
        except Exception:
            log = Path(env["XDG_STATE_HOME"]) / "vesper-studio/server.log"
            if log.is_file():
                print(log.read_text()[-8000:], file=sys.stderr)
            raise
        finally:
            run("--stop", check=False)
        assert run("--status", check=False).returncode == 1
        assert not (Path(env["XDG_DATA_HOME"]) / "gnome-shell/extensions").exists()
    print("AppImage smoke test passed")


if __name__ == "__main__":
    main()
