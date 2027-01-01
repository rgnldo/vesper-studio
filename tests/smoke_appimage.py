"""Exercise the packaged runtime with isolated HOME/XDG and no GNOME writes.

O AppImage do fluxo ArrumAI tem como AppRun o binário Tauri (janela nativa).
Sem display no CI, o smoke extrai o AppImage e exercita o runtime embutido:
servidor Python (sidecar) + interface React servida em /static/.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path


def main():
    image = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="vesper-smoke-") as directory:
        root = Path(directory)
        env = os.environ.copy()
        env.update(HOME=str(root), VESPER_STUDIO_DRY_RUN="1", VESPER_STUDIO_NO_BROWSER="1")
        for name, suffix in (
            ("XDG_DATA_HOME", "data"),
            ("XDG_STATE_HOME", "state"),
            ("XDG_CONFIG_HOME", "config"),
            ("XDG_CACHE_HOME", "cache"),
        ):
            env[name] = str(root / suffix)

        extracted = subprocess.run(
            [image, "--appimage-extract"], cwd=root, env=env, text=True,
            capture_output=True, timeout=180,
        )
        if extracted.returncode != 0:
            print(extracted.stdout[-2000:], extracted.stderr[-2000:], file=sys.stderr)
            raise SystemExit(extracted.returncode)
        appdir = root / "squashfs-root"
        apprun = appdir / "AppRun"
        assert apprun.is_file() and os.access(apprun, os.X_OK), "AppRun (Tauri) ausente"
        bundled = appdir / "server" / "vesper-studio"
        assert bundled.is_file(), "backend sidecar ausente em server/vesper-studio"
        for asset in ("static/index.html", "static/assets", "live-core", "themes", "blur-my-shell"):
            assert (appdir / "server" / "_internal" / asset).exists(), asset

        def run(*args, check=True):
            return subprocess.run(
                [str(bundled), *args], env=env, check=check, text=True,
                capture_output=True, timeout=60,
            )

        assert "Vesper" in run("--version").stdout
        try:
            url = run("--serve").stdout.strip().splitlines()[-1]
            assert url.startswith("http://127.0.0.1:")
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(url + "/api/health", timeout=5) as response:
                assert json.load(response)["app"] == "vesper-studio"
            with opener.open(url, timeout=5) as response:
                html = response.read().decode()
                assert "Vesper" in html and 'id="root"' in html
            token = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
            selected = root / "selected-live"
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
            with opener.open(url + "/api/state", timeout=15) as response:
                state = json.load(response)["state"]
                assert "authorial" in state["theme"] and "blurmy" in state
            with opener.open(url + "/api/authorial-themes/preview?id=nord/night", timeout=10) as response:
                assert response.status == 200 and "svg" in response.headers.get("Content-Type", "")
            asset = re.search(r'/static/assets/index-[^"]+\.js', html).group(0)
            with opener.open(url + asset, timeout=5) as response:
                assert response.status == 200 and len(response.read()) > 1000
            saved = root / "config" / "vesper-studio" / "library.json"
            assert json.loads(saved.read_text())["live_folders"] == [str(selected)]
            assert json.loads(run("--status").stdout)["ok"]
            assert run("--serve").stdout.strip().splitlines()[-1] == url
            request = urllib.request.Request(
                url + "/api/theme", data=b'{"shell_theme":""}',
                headers={"Content-Type": "application/json", "X-CSRF-Token": token, "Origin": url},
            )
            with opener.open(request, timeout=30) as response:
                assert json.load(response)["ok"]
        except Exception:
            log = root / "state" / "vesper-studio" / "server.log"
            if log.is_file():
                print(log.read_text()[-8000:], file=sys.stderr)
            raise
        finally:
            run("--stop", check=False)
        assert run("--status", check=False).returncode == 1
        assert not (root / "data" / "gnome-shell" / "extensions").exists()
    print("AppImage smoke test passed")


if __name__ == "__main__":
    main()
