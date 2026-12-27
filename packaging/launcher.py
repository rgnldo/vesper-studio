"""Vesper AppImage entry point. No GNOME mutation until the server is started."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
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
        if not isinstance(data.get("pid"), int) or isinstance(data.get("pid"), bool) or data["pid"] <= 1:
            return {}
        if not re.fullmatch(r"[0-9]+", str(data.get("start", ""))):
            return {}
        return data
    except (OSError, ValueError):
        return {}


def process_identity(pid: int) -> dict | None:
    """Identidade verificável do processo: dono, início e comando."""
    try:
        if Path(f"/proc/{pid}").stat().st_uid != os.getuid():
            return None
        stat_fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError, IndexError):
        return None
    if stat_fields[0] == "Z":
        return None
    return {"pid": pid, "start": stat_fields[19], "cmdline": cmdline}


def stop(state: dict) -> None:
    pid = state["pid"]
    identity = process_identity(pid)
    if identity is None or str(identity["start"]) != str(state["start"]):
        raise RuntimeError("O PID registrado não corresponde mais ao servidor; nada foi encerrado.")
    if b"--internal-server" not in identity["cmdline"] or not any(b"vesper" in arg for arg in identity["cmdline"]):
        raise RuntimeError("O PID não pertence ao Vesper; nenhum processo foi encerrado.")
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        if not health(state["port"]):
            return
        time.sleep(0.1)
    raise RuntimeError("O servidor ainda está encerrando. Tente novamente.")


def prune_stale_runtimes() -> None:
    """Extrair cada build custa ~43 MB; versões antigas sem processo vivo são removidas."""
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "vesper-studio" / "runtime"
    if not root.is_dir():
        return
    live = set()
    # O processo atual ainda não tem --internal-server no argv quando a
    # limpeza roda; o runtime em uso é obtido do próprio executável.
    for candidate in (sys.executable, "/proc/self/exe"):
        match = re.search(r"vesper-studio/runtime/([a-f0-9]{64})/", str(candidate))
        if match:
            live.add(match.group(1))
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            exe = entry.joinpath("exe").readlink()
            args = entry.joinpath("cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if b"--internal-server" in args and any(b"vesper" in arg for arg in args):
            for arg in args:
                if b"vesper-studio/runtime/" in arg or b"vesper-studio/runtime/" in os.fsdecode(exe):
                    token = os.fsdecode(arg if b"vesper-studio/runtime/" in arg else exe)
                    segment = token.split("vesper-studio/runtime/", 1)[1].split("/", 1)[0]
                    if re.fullmatch(r"[a-f0-9]{64}", segment):
                        live.add(segment)
    for directory in root.iterdir():
        if directory.name in live or not re.fullmatch(r"[a-f0-9]{64}", directory.name):
            continue
        shutil.rmtree(directory, ignore_errors=True)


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
    os.chmod(home, 0o700)  # diretórios preexistentes podem ter permissão mais ampla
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
            prune_stale_runtimes()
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
                        child_start = process_identity(child.pid)
                        if child_start is None:
                            continue
                        state = {"port": port, "pid": child.pid,
                                 "start": child_start["start"], "version": server.VERSION}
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
