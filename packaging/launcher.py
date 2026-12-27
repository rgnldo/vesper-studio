"""Vesper AppImage entry point. No GNOME mutation until the server is started."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser

APP_ID = "vesper-studio"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


def command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve())]


def health(port: int) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=1) as response:
            result = json.load(response)
        return result if result.get("ok") and result.get("app") == APP_ID else {}
    except (OSError, ValueError):
        return {}


def read_state(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            return {}
        if not isinstance(data.get("port"), int) or not 1024 <= data["port"] <= 65535:
            return {}
        return data
    except (OSError, ValueError):
        return {}


def stop(state: dict) -> None:
    pid = state.get("pid")
    if not isinstance(pid, int) or pid <= 1:
        raise RuntimeError("PID inválido; nenhum processo foi encerrado.")
    args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    if b"--internal-server" not in args or not any(b"vesper" in arg for arg in args):
        raise RuntimeError("O PID não pertence ao Vesper; nenhum processo foi encerrado.")
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        if not health(state["port"]):
            return
        time.sleep(0.1)
    raise RuntimeError("O servidor ainda está encerrando. Tente novamente.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Vesper — Desktop in Motion")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--version", action="store_true")
    action.add_argument("--serve", "--no-browser", "--url", action="store_true")
    action.add_argument("--status", action="store_true")
    action.add_argument("--stop", action="store_true")
    action.add_argument("--foreground", action="store_true")
    action.add_argument("--internal-server", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port deve ficar entre 0 e 65535")
    import server
    if args.version:
        print(f"Vesper {server.VERSION}")
        return 0
    if args.internal_server or args.foreground:
        port = (args.port or 8765) if args.foreground else args.port
        sys.argv = [sys.argv[0], "--port", str(port)]
        return server.main()
    home = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / APP_ID
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    state_path = home / "instance.json"
    with (home / "instance.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_state(state_path)
        running = health(state["port"]) if state else {}
        if args.status:
            print(json.dumps(running or {"ok": False}))
            return 0 if running else 1
        if args.stop:
            if running:
                stop(state)
            state_path.unlink(missing_ok=True)
            return 0
        if running and running["version"] != server.VERSION:
            raise RuntimeError("Outra versão está ativa. Execute --stop antes de atualizar.")
        if not running:
            # The server binds port 0 to let the OS allocate an available port.
            # Discover the actual port from its flushed startup line.
            log_path = home / "server.log"
            offset = log_path.stat().st_size if log_path.exists() else 0
            with log_path.open("a") as log:
                child = subprocess.Popen(
                    command() + ["--internal-server", "--port", str(args.port)],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    start_new_session=True, close_fds=True,
                )
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(f"Falha ao iniciar. Consulte {log_path}")
                with log_path.open() as log:
                    log.seek(offset)
                    lines = log.read().splitlines()
                for line in lines:
                    marker = "http://127.0.0.1:"
                    if marker not in line:
                        continue
                    try:
                        port = int(line.rsplit(marker, 1)[1].strip())
                    except ValueError:
                        continue
                    if health(port):
                        state = {"port": port, "pid": child.pid, "version": server.VERSION}
                        temporary = state_path.with_suffix(".tmp")
                        temporary.write_text(json.dumps(state))
                        temporary.chmod(0o600)
                        temporary.replace(state_path)
                        break
                else:
                    time.sleep(0.1)
                    continue
                break
            else:
                child.terminate()
                raise RuntimeError(f"Tempo limite de inicialização. Consulte {log_path}")
        url = f"http://127.0.0.1:{state['port']}"
    print(url)
    if not args.serve and os.environ.get("VESPER_STUDIO_NO_BROWSER") != "1":
        webbrowser.open(url)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError) as error:
        print(f"Vesper: {error}", file=sys.stderr)
        raise SystemExit(1)
