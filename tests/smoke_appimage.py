"""Exercise the packaged runtime with isolated HOME/XDG and no GNOME writes."""
import json
import os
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
                assert "Vesper" in response.read().decode()
            with opener.open(url + "/static/app.js", timeout=5) as response:
                assert response.status == 200
            assert json.loads(run("--status").stdout)["ok"]
            assert run("--serve").stdout.strip().splitlines()[-1] == url
        finally:
            run("--stop", check=False)
        assert run("--status", check=False).returncode == 1
        assert not (Path(env["XDG_DATA_HOME"]) / "gnome-shell/extensions").exists()
    print("AppImage smoke test passed")


if __name__ == "__main__":
    main()
