"""Vesper AppImage entry point. No GNOME mutation until the server is started."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import ssl
import subprocess
import sys
import time
import urllib.request
import webbrowser

APP_ID = "vesper-studio"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


def configure_ca_bundle() -> None:
    """Use the host trust store when the bundled OpenSSL has different defaults."""
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return
    for candidate in ("/etc/pki/tls/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if Path(candidate).is_file():
            os.environ["SSL_CERT_FILE"] = candidate
            return


configure_ca_bundle()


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
    # Qualquer processo executando de dentro de um runtime é protegido,
    # inclusive uso em --foreground; só o argv não bastaria.
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            exe = entry.joinpath("exe").readlink()
        except OSError:
            continue
        match = re.search(r"vesper-studio/runtime/([a-f0-9]{64})/", os.fsdecode(exe))
        if match:
            live.add(match.group(1))
    for directory in root.iterdir():
        if directory.name in live or not re.fullmatch(r"[a-f0-9]{64}", directory.name):
            continue
        shutil.rmtree(directory, ignore_errors=True)


def scan_internal_servers() -> list[dict]:
    """Servidores internos vivos do usuário, mesmo sem estado válido no disco."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            cmdline = entry.joinpath("cmdline").read_bytes().split(b"\0")
            stat_fields = entry.joinpath("stat").read_text().rsplit(")", 1)[1].split()
        except (OSError, ValueError, IndexError):
            continue
        if stat_fields[0] == "Z" or b"--internal-server" not in cmdline:
            continue
        if not any(b"vesper-studio/runtime/" in arg for arg in cmdline):
            continue
        found.append({"pid": int(entry.name), "start": stat_fields[19]})
    return found


def port_from_log(log_path: Path) -> int | None:
    try:
        text = log_path.read_text()
    except OSError:
        return None
    marker = "http://127.0.0.1:"
    seen = set()
    for line in reversed(text.splitlines()):
        if marker not in line:
            continue
        try:
            port = int(line.rsplit(marker, 1)[1].strip())
        except ValueError:
            continue
        if 1024 <= port <= 65535 and port not in seen:
            seen.add(port)
            if health(port):
                return port
    return None


def adopt_running(home: Path, state_path: Path) -> dict:
    """Reconstrói o estado a partir de um servidor vivo sem estado válido."""
    servers = scan_internal_servers()
    if not servers:
        return {}
    port = port_from_log(home / "server.log")
    if not port:
        return {}
    running = health(port)
    if not running:
        return {}
    identity = next((s for s in servers if s["pid"] == running.get("pid")), servers[0])
    state = {"port": port, "pid": identity["pid"], "start": identity["start"],
             "version": running["version"]}
    temporary = state_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state))
    temporary.chmod(0o600)
    temporary.replace(state_path)
    return state


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3]) if re.search(r"\d", text) else ()


def parse_checksum(text: str, filename: str) -> str | None:
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == filename and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            return parts[0]
    return None


def fetch_release(repo: str) -> dict:
    # A API do GitHub tem limite de taxa sem autenticação; o redirecionamento
    # de releases/latest resolve a última tag sem cota.
    request = urllib.request.Request(
        f"https://github.com/{repo}/releases/latest",
        headers={"User-Agent": "vesper-studio-launcher"},
    )
    with urllib.request.urlopen(request, timeout=15, context=ssl_context()) as response:
        final = response.geturl()
    tag = final.rstrip("/").rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9._-]+", tag):
        raise RuntimeError("Resposta inválida do GitHub.")
    return {"tag_name": tag, "assets": []}


def ssl_context() -> "ssl.SSLContext":
    """Contexto TLS com CAs confiáveis independentes do OPENSSLDIR do build.

    O PyInstaller empacota o OpenSSL do ambiente de build, cujo OPENSSLDIR pode
    não existir na máquina do usuário (Debian usa /usr/lib/ssl; Fedora/Bluefin
    usa /etc/pki/tls). Sem isso, --update falha com CERTIFICATE_VERIFY_FAILED.
    Prefere o bundle do certifi; usa o caminho do OpenSSL como última opção.
    """
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    except Exception:
        for cafile in ("/etc/pki/tls/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
            if Path(cafile).is_file():
                context.load_verify_locations(cafile=cafile)
                break
    return context


def download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "vesper-studio-launcher"})
    with urllib.request.urlopen(request, timeout=60, context=ssl_context()) as response, destination.open("wb") as file:
        shutil.copyfileobj(response, file)


def update_from_github(install_path: Path, current_version: str, repo: str) -> str:
    """Baixa o release publicado, confere o SHA-256 e substitui o AppImage.

    O processo em execução usa a cópia já extraída em ~/.local/share; trocar o
    arquivo no disco é seguro com o servidor ativo.
    """
    if os.environ.get("APPIMAGE") != str(install_path) or not install_path.is_file():
        raise RuntimeError("A atualização automática exige o AppImage instalado.")
    release = fetch_release(repo)
    tag = str(release["tag_name"]).lstrip("v")
    if version_tuple(tag) <= version_tuple(current_version):
        return f"Já está na versão mais recente ({current_version})."
    name = f"Vesper-{tag}-x86_64.AppImage"
    assets = {asset.get("name"): asset.get("browser_download_url") for asset in release.get("assets", [])}
    url = assets.get(name) or f"https://github.com/{repo}/releases/download/{tag}/{name}"
    checksum_url = assets.get(name + ".sha256") or f"{url}.sha256"
    temporary = install_path.with_name(f".{install_path.name}.update-{tag}")
    checksum_file = temporary.with_name(temporary.name + ".sha256")
    try:
        download(url, temporary)
        download(checksum_url, checksum_file)
        expected = parse_checksum(checksum_file.read_text(), name)
        digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
        if not expected or digest != expected:
            actual = digest[:12] if digest else "n/a"
            announced = expected[:12] if expected else "nenhum checksum válido no arquivo"
            raise RuntimeError(
                "Checksum SHA-256 não confere; atualização descartada "
                f"(anunciado {announced}, obtido {actual})."
            )
        os.chmod(temporary, 0o755)
        try:
            os.replace(temporary, install_path)
        except OSError as error:
            raise RuntimeError(
                f"Não foi possível substituir {install_path.name}: {error.strerror}. "
                "Feche o Vesper (vesper-studio --stop) e tente novamente."
            ) from error
    finally:
        temporary.unlink(missing_ok=True)
        checksum_file.unlink(missing_ok=True)
    return f"Atualizado para {tag}. Reabra o Vesper para usar a nova versão."


def main() -> int:
    parser = argparse.ArgumentParser(description="Vesper — Desktop in Motion")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--version", action="store_true")
    action.add_argument("--serve", "--no-browser", "--url", action="store_true")
    action.add_argument("--status", action="store_true")
    action.add_argument("--stop", action="store_true")
    action.add_argument("--update", action="store_true",
                        help="Baixa o último release, confere o SHA-256 e substitui o AppImage")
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
    if args.update:
        install_path = Path(os.environ.get("APPIMAGE") or sys.argv[0]).resolve()
        message = update_from_github(install_path, server.VERSION, "rgnldo/vesper-studio")
        print(message)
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
            if not running and scan_internal_servers():
                state = adopt_running(home, state_path)
                running = health(state["port"]) if state else {}
            print(json.dumps(running or {"ok": False}))
            return 0 if running else 1
        if args.stop:
            if running:
                stop(state)
            # Servidores residuais de versões antigas (sem estado válido)
            # também pertencem ao Vesper; encerrá-los não deixa órfãos.
            for extra in scan_internal_servers():
                identity = process_identity(extra["pid"])
                if (identity and str(identity["start"]) == str(extra["start"])
                        and b"--internal-server" in identity["cmdline"]):
                    os.kill(extra["pid"], signal.SIGTERM)
            state_path.unlink(missing_ok=True)
            return 0
        if not running and scan_internal_servers():
            # Estado ausente, corrompido ou de formato antigo: adotar o
            # servidor vivo evita iniciar um segundo em paralelo.
            state = adopt_running(home, state_path)
            running = health(state["port"]) if state else {}
            if not running:
                raise RuntimeError(
                    "Existe um servidor Vesper ativo que não responde. "
                    "Use --stop ou reinicie a sessão antes de abrir."
                )
        if running and running["version"] != server.VERSION:
            # O servidor ativo pertence a uma versão anterior do próprio
            # Vesper; encerrá-lo é seguro e deixa esta versão assumir em vez
            # de bloquear a abertura com "Outra versão está ativa".
            try:
                stop(state)
            except RuntimeError:
                pass
            for _ in range(50):
                if not health(state["port"]):
                    break
                time.sleep(0.1)
            for extra in scan_internal_servers():
                identity = process_identity(extra["pid"])
                if identity and b"--internal-server" in identity["cmdline"]:
                    os.kill(extra["pid"], signal.SIGTERM)
            state_path.unlink(missing_ok=True)
            state = None
            running = {}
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
