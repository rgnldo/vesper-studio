"""Vesper Studio — GNOME Tweaks como AppImage, com atualização integrada.

O GNOME Tweaks não está disponível no Flathub nem na imagem do Bluefin Dakota
(GNOME OS). O pacote oficial do Debian é "Architecture: all": só contém Python
e dados, e usa GTK 4, libadwaita e PyGObject do próprio sistema. Por isso é
possível remontá-lo como AppImage sem carregar bibliotecas do host.

Este módulo:
  * consulta a versão mais recente no pool do Debian;
  * baixa o .deb, extrai, aplica o patch de caminhos relativos ao APPDIR,
    compila o schema e gera um AppImage com o appimagetool;
  * testa o AppImage novo (versão + abertura real da janela) antes de instalar;
  * instala com rollback do AppImage anterior e atualiza ícone, atalho, symlink
    e o registro no AppManager.

Nada aqui usa sudo; tudo fica em ~/Applications, ~/.local e ~/.cache.
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

APP_ID = "vesper-studio"
HOME = Path.home().resolve()
CACHE_HOME = Path(os.environ.get("XDG_CACHE_HOME") or (HOME / ".cache"))
STATE_HOME = Path(os.environ.get("XDG_STATE_HOME") or (HOME / ".local/state"))
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or (HOME / ".config"))
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or (HOME / ".local/share"))
STATE_DIR = STATE_HOME / APP_ID

TWEAKS_APP_NAME = "GNOME Tweaks"
TWEAKS_APP_PATH = HOME / "Applications" / "GnomeTweaks"
TWEAKS_VERSION_FILE = HOME / "Applications" / ".gnome-tweaks.version"
TWEAKS_DESKTOP = DATA_HOME / "applications" / "org.gnome.tweaks.desktop"
TWEAKS_ICON_NAME = "org.gnome.tweaks"
TWEAKS_ICON_SVG = DATA_HOME / "icons" / "hicolor" / "scalable" / "apps" / f"{TWEAKS_ICON_NAME}.svg"
TWEAKS_ICON_PNG_256 = DATA_HOME / "icons" / "hicolor" / "256x256" / "apps" / f"{TWEAKS_ICON_NAME}.png"
TWEAKS_BIN_LINK = HOME / ".local/bin" / "gnome-tweaks"
TWEAKS_APPMANAGER_DIR = DATA_HOME / "app-manager"
TWEAKS_APPMANAGER_JSON = TWEAKS_APPMANAGER_DIR / "installations.json"
TWEAKS_APPMANAGER_BIN = HOME / "Applications" / "AppManager"

TWEAKS_POOL_URL = "https://deb.debian.org/debian/pool/main/g/gnome-tweaks/"
TWEAKS_APPIMAGETOOL_URL = (
    "https://github.com/AppImage/AppImageKit/releases/download/continuous/"
    "appimagetool-x86_64.AppImage"
)
TWEAKS_CACHE_DIR = CACHE_HOME / APP_ID / "gnome-tweaks"
TWEAKS_APPIMAGETOOL = TWEAKS_CACHE_DIR / "appimagetool-x86_64.AppImage"
TWEAKS_STATE_FILE = STATE_DIR / "gnome-tweaks.json"
TWEAKS_CHECK_TTL = 600  # segundos entre consultas automáticas ao pool do Debian
TWEAKS_NETWORK_TIMEOUT = 15
TWEAKS_GUI_SMOKE_SECONDS = 7
DRY_RUN = os.environ.get("VESPER_STUDIO_DRY_RUN") == "1"


class TweaksError(Exception):
    """Erro com código HTTP, no mesmo formato do AppError do servidor."""

    def __init__(self, message: str, status: int = 500) -> None:
        super().__init__(message)
        self.status = status


# Dependências GI exigidas pelo GNOME Tweaks 49.x. São conferidas no host antes
# de trocar o AppImage: se um upgrade do GNOME OS remover alguma, a atualização
# é cancelada com uma mensagem clara em vez de instalar um app que não abre.
TWEAKS_GI_DEPS = (
    ("Gtk", "4.0", "gir1.2-gtk-4.0"),
    ("Gdk", "4.0", "gir1.2-gtk-4.0"),
    ("Adw", "1", "gir1.2-adw-1"),
    ("GDesktopEnums", "3.0", "gir1.2-gdesktopenums-3.0"),
    ("GnomeDesktop", "4.0", "gir1.2-gnomedesktop-4.0"),
    ("GUdev", "1.0", "gir1.2-gudev-1.0"),
    ("Notify", "0.7", "gir1.2-notify-0.7"),
    ("Pango", "1.0", "gir1.2-pango-1.0"),
    ("Gio", "2.0", "gir1.2-glib-2.0"),
)

TWEAKS_DEFS_HEADER = """import os

_APPDIR = os.environ.get("APPDIR", "")
_PREFIX = _APPDIR if _APPDIR else ""
"""

TWEAKS_APPRUN = """#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export APPDIR="$HERE"
export PYTHONPATH="$HERE/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
export XDG_DATA_DIRS="$HERE/usr/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
export GSETTINGS_SCHEMA_DIR="$HERE/usr/share/glib-2.0/schemas:/usr/share/glib-2.0/schemas"
export PATH="$HERE/usr/bin:$PATH"
exec /usr/bin/python3 "$HERE/usr/bin/gnome-tweaks" "$@"
"""


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _run(
    args: list[str],
    timeout: float = 30,
    env: dict | None = None,
) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except FileNotFoundError as exc:
        raise TweaksError(f"Comando não encontrado: {args[0]}", 500) from exc
    except subprocess.TimeoutExpired as exc:
        raise TweaksError(f"Tempo esgotado ao executar {args[0]}.", 500) from exc


def _output_tail(result: subprocess.CompletedProcess | subprocess.TimeoutExpired, limit: int = 500) -> str:
    stdout = result.stdout if isinstance(result.stdout, str) else (result.stdout or b"").decode("utf-8", "replace")
    stderr = result.stderr if isinstance(result.stderr, str) else (result.stderr or b"").decode("utf-8", "replace")
    return ((stderr or "") + "\n" + (stdout or "")).strip()[-limit:]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _deb_upstream(version: str) -> str:
    """Remove época e revisão Debian: '1:49.0-1' -> '49.0'."""
    value = version.split(":", 1)[-1]
    return value.rsplit("-", 1)[0] if "-" in value else value


def _char_order(char: str) -> int:
    if char == "~":
        return -1
    if char == "":
        return 0
    if char.isalpha():
        return ord(char)
    return ord(char) + 256


def _verrevcmp(left: str, right: str) -> int:
    """Comparação de versão no estilo dpkg (parte upstream ou revisão)."""
    i = j = 0
    while i < len(left) or j < len(right):
        first_diff = 0
        while (i < len(left) and not left[i].isdigit()) or (j < len(right) and not right[j].isdigit()):
            lc = left[i] if i < len(left) and not left[i].isdigit() else ""
            rc = right[j] if j < len(right) and not right[j].isdigit() else ""
            if _char_order(lc) != _char_order(rc):
                return _char_order(lc) - _char_order(rc)
            if lc:
                i += 1
            if rc:
                j += 1
        while i < len(left) and left[i] == "0":
            i += 1
        while j < len(right) and right[j] == "0":
            j += 1
        while i < len(left) and left[i].isdigit() and j < len(right) and right[j].isdigit():
            if not first_diff:
                first_diff = ord(left[i]) - ord(right[j])
            i += 1
            j += 1
        if i < len(left) and left[i].isdigit():
            return 1
        if j < len(right) and right[j].isdigit():
            return -1
        if first_diff:
            return first_diff
    return 0


def _deb_version_cmp(left: str, right: str) -> int:
    """Compara duas versões Debian; > 0 significa que 'left' é mais nova."""
    def split(value: str) -> tuple[int, str, str]:
        epoch = 0
        rest = value
        if ":" in rest:
            raw_epoch, rest = rest.split(":", 1)
            try:
                epoch = int(raw_epoch)
            except ValueError:
                epoch = 0
        if "-" in rest:
            upstream, revision = rest.rsplit("-", 1)
        else:
            upstream, revision = rest, "0"
        return epoch, upstream, revision

    le, lu, lr = split(left)
    re_, ru, rr = split(right)
    if le != re_:
        return le - re_
    result = _verrevcmp(lu, ru)
    if result:
        return result
    return _verrevcmp(lr, rr)


# ---------------------------------------------------------------------------
# Estado e consulta ao Debian
# ---------------------------------------------------------------------------


def _read_state() -> dict:
    try:
        data = json.loads(TWEAKS_STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(state: dict) -> None:
    try:
        TWEAKS_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = TWEAKS_STATE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, TWEAKS_STATE_FILE)
    except OSError:
        pass


def _appmanager_entry() -> dict:
    try:
        data = json.loads(TWEAKS_APPMANAGER_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    for item in data.get("installations", []):
        if isinstance(item, dict) and item.get("installed_path") == str(TWEAKS_APP_PATH):
            return item
    return {}


def _process_running(needle: str) -> bool:
    """True se algum processo do usuário tem 'needle' na linha de comando."""
    proc = Path("/proc")
    try:
        entries = list(proc.iterdir())
    except OSError:
        return False
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if needle.encode() in raw.replace(b"\x00", b" "):
            return True
    return False


def _installed_deb_version(state: dict) -> str:
    """Versão do pacote instalado, com tolerância a instalações antigas."""
    installed = str(state.get("deb_version") or "").strip()
    if installed:
        return installed
    try:
        text = TWEAKS_VERSION_FILE.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        pass
    entry = _appmanager_entry()
    return str(entry.get("version") or "").strip()


def _needs_update(installed: str, latest: str) -> bool:
    if not latest:
        return False
    if not installed:
        return True
    cmp = _deb_version_cmp(latest, installed)
    if cmp <= 0:
        return False
    # Instalações antigas registram no AppManager só a versão upstream
    # ("49.0"). Se o pacote mais novo for "49.0-1", é o mesmo upstream.
    if "-" not in installed and _deb_upstream(latest) == installed:
        return False
    return True


def _tweaks_latest_deb(timeout: int = TWEAKS_NETWORK_TIMEOUT) -> tuple[str, str, str]:
    """Consulta o pool do Debian e devolve (versão, arquivo, URL) mais recente."""
    req = urllib.request.Request(TWEAKS_POOL_URL, headers={"User-Agent": APP_ID})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            html = response.read().decode("utf-8", "replace")
    except Exception as exc:
        raise TweaksError(f"Não foi possível consultar o Debian: {exc}", 502) from exc
    names = set(re.findall(r'href="(gnome-tweaks_[^"/]+_all\.deb)"', html))
    candidates: list[tuple[str, str]] = []
    for name in names:
        match = re.fullmatch(r"gnome-tweaks_(.+)_all\.deb", name)
        if match:
            candidates.append((match.group(1), name))
    if not candidates:
        raise TweaksError("Não foi possível localizar o pacote gnome-tweaks no Debian.", 502)
    # Ordena com a mesma comparação do dpkg (mais nova primeiro).
    best_version, best_name = candidates[0]
    for version, name in candidates[1:]:
        if _deb_version_cmp(version, best_version) > 0:
            best_version, best_name = version, name
    return best_version, best_name, TWEAKS_POOL_URL + best_name


def _resolve_network_failure(exc: Exception) -> str:
    detail = str(exc)
    if isinstance(exc, TweaksError):
        detail = str(exc)
    if any(token in detail.lower() for token in ("timed out", "timeout", "temporary failure", "name or service")):
        return f"Sem acesso ao Debian (verifique a internet): {detail}"
    return detail


def tweaks_status(force: bool = False) -> dict:
    """Estado do GNOME Tweaks: versão instalada, última no Debian, atualização.

    Por padrão usa apenas o cache local (resposta instantânea, sem rede). Com
    force=True consulta o pool do Debian; falhas de rede não derrubam a UI e
    são devolvidas no campo 'error', preservando o último resultado conhecido.
    """
    state = _read_state()
    installed = TWEAKS_APP_PATH.is_file()
    installed_deb = _installed_deb_version(state) if installed else ""
    latest = str(state.get("latest_deb_version") or "")
    checked_at = float(state.get("latest_checked_at") or 0)
    error = ""

    def check() -> None:
        nonlocal latest, checked_at, error
        try:
            latest, _name, _url = _tweaks_latest_deb()
            checked_at = time.time()
            state.update(latest_deb_version=latest, latest_checked_at=checked_at)
            _write_state(state)
            error = ""
        except Exception as exc:  # rede fora do ar, Debian mudou etc.
            error = _resolve_network_failure(exc)

    if force:
        check()
    elif not latest or (time.time() - checked_at) > TWEAKS_CHECK_TTL:
        # Sem cache: não bloqueia a abertura da UI; o frontend pede a
        # verificação em segundo plano (force=True).
        pass

    update_available = installed and _needs_update(installed_deb, latest)
    entry = _appmanager_entry()
    return {
        "name": TWEAKS_APP_NAME,
        "installed": installed,
        "installed_path": str(TWEAKS_APP_PATH),
        "installed_version": installed_deb,
        "shown_version": _deb_upstream(installed_deb) or installed_deb,
        "latest_version": latest,
        "latest_shown_version": _deb_upstream(latest) or latest,
        "last_checked": (
            datetime.datetime.fromtimestamp(checked_at).isoformat(timespec="seconds") if checked_at else ""
        ),
        "update_available": update_available,
        "registered": bool(entry),
        "registered_version": str(entry.get("version") or ""),
        "state": "installed" if installed else "missing",
        "error": error,
        "appmanager_running": _process_running(str(TWEAKS_APPMANAGER_BIN)),
        "tweaks_running": installed and _process_running(str(TWEAKS_APP_PATH)),
    }


# ---------------------------------------------------------------------------
# Construção do AppImage
# ---------------------------------------------------------------------------


def _tweaks_missing_deps() -> list[str]:
    """Confere se o host tem as typelibs GI exigidas pelo pacote."""
    checks = [(ns, ver, pkg) for ns, ver, pkg in TWEAKS_GI_DEPS]
    code = (
        "import gi, importlib\n"
        "missing = []\n"
        f"for ns, ver, pkg in {checks!r}:\n"
        "    try:\n"
        "        gi.require_version(ns, ver)\n"
        "        importlib.import_module('gi.repository.' + ns)\n"
        "    except Exception:\n"
        "        missing.append(pkg)\n"
        "print('\\n'.join(missing))\n"
    )
    result = _run(["python3", "-c", code], timeout=40)
    if result.returncode != 0:
        raise TweaksError(
            "Não foi possível verificar as dependências do host: " + _output_tail(result, 300),
            500,
        )
    return [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]


def _tweaks_ar_members(blob: bytes) -> list[tuple[str, bytes]]:
    if not blob.startswith(b"!<arch>\n"):
        raise TweaksError("Pacote .deb inválido (formato ar).", 502)
    pos, members = 8, []
    while pos + 60 <= len(blob):
        header = blob[pos : pos + 60]
        pos += 60
        name = header[:16].decode("ascii", "replace").strip().rstrip("/")
        try:
            size = int(header[48:58].decode("ascii", "replace").strip() or "0")
        except ValueError as exc:
            raise TweaksError("Pacote .deb inválido (cabeçalho ar).", 502) from exc
        if size < 0 or pos + size > len(blob):
            raise TweaksError("Pacote .deb truncado.", 502)
        members.append((name, blob[pos : pos + size]))
        pos += size + (size % 2)
    return members


def _tweaks_control_fields(control_text: str) -> dict:
    fields: dict[str, str] = {}
    key = None
    for line in control_text.splitlines():
        if line[:1] in (" ", "\t") and key:
            fields[key] += " " + line.strip()
        elif ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            fields[key] = value.strip()
    return fields


def _tweaks_ensure_appimagetool() -> Path:
    tool = TWEAKS_APPIMAGETOOL
    if tool.is_file() and tool.stat().st_size > 1_000_000:
        return tool
    TWEAKS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = tool.with_name(tool.name + ".tmp")
    req = urllib.request.Request(TWEAKS_APPIMAGETOOL_URL, headers={"User-Agent": APP_ID})
    try:
        with urllib.request.urlopen(req, timeout=180) as response, tmp.open("wb") as target:
            shutil.copyfileobj(response, target)
        os.chmod(tmp, 0o755)
        os.replace(tmp, tool)
    except Exception as exc:
        raise TweaksError(f"Não foi possível baixar o appimagetool: {exc}", 502) from exc
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return tool


def _patch_tweaks_defs(source: str, upstream_version: str) -> str:
    """Reescreve defs.py para usar caminhos relativos ao APPDIR.

    Mantém constantes desconhecidas (de versões futuras) intactas e falha de
    forma explícita se alguma constante conhecida sumir, em vez de gerar um
    AppImage quebrado.
    """
    replacements = {
        "DATA_DIR": '_PREFIX + "/usr/share"',
        "PKG_DATA_DIR": 'DATA_DIR + "/gnome-tweaks"',
        "GSETTINGS_SCHEMA_DIR": 'DATA_DIR + "/glib-2.0/schemas"',
        "TWEAK_DIR": '_PREFIX + "/usr/lib/python3/dist-packages/gtweak/tweaks"',
        "VERSION": json.dumps(upstream_version),
        "LOCALE_DIR": 'DATA_DIR + "/locale"',
    }
    patched = source
    for name, value in replacements.items():
        pattern = re.compile(rf"^{name}\s*=\s*.*$", re.MULTILINE)
        patched, count = pattern.subn(f"{name} = {value}", patched, count=1)
        if count != 1:
            raise TweaksError(
                f"O defs.py do gnome-tweaks não tem a constante esperada '{name}'; "
                "o formato do pacote mudou e o rebuild precisa ser revisto.",
                502,
            )
    # Substitui um eventual bloco de imports inicial por um único import de os.
    patched = re.sub(r"^import os\s*\n", "", patched, count=1, flags=re.MULTILINE)
    return TWEAKS_DEFS_HEADER + patched.lstrip("\n")


def _write_desktop_file() -> None:
    appmanager = str(TWEAKS_APPMANAGER_BIN)
    app_path = str(TWEAKS_APP_PATH)
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Tweaks\n"
        "GenericName=Customize GNOME\n"
        "Comment=Ajuste opções avançadas do GNOME (fontes, temas, janelas, extensões)\n"
        f'Exec="{app_path}" %U\n'
        f"Icon={TWEAKS_ICON_NAME}\n"
        "Terminal=false\n"
        "Categories=GNOME;GTK;Settings;DesktopSettings;X-GNOME-Settings-Panel;X-GNOME-PersonalSettings;\n"
        "OnlyShowIn=GNOME;\n"
        "Keywords=gnome;ajustes;fontes;temas;extensoes;\n"
        "StartupNotify=true\n"
        "StartupWMClass=gnome-tweaks\n"
        "Actions=Uninstall;\n"
        "\n"
        "[Desktop Action Uninstall]\n"
        "Name=Move to Trash\n"
        f'Exec="{appmanager}" uninstall "{app_path}"\n'
        "Icon=user-trash\n"
    )
    TWEAKS_DESKTOP.parent.mkdir(parents=True, exist_ok=True)
    TWEAKS_DESKTOP.write_text(content, encoding="utf-8")
    os.chmod(TWEAKS_DESKTOP, 0o644)
    if shutil.which("update-desktop-database"):
        _run(["update-desktop-database", str(TWEAKS_DESKTOP.parent)], timeout=20)


def _install_icons(svg_source: Path) -> None:
    hicolor = DATA_HOME / "icons" / "hicolor"
    scalable = hicolor / "scalable" / "apps" / f"{TWEAKS_ICON_NAME}.svg"
    scalable.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(svg_source, scalable)
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        for size in (48, 64, 128, 256):
            folder = hicolor / f"{size}x{size}" / "apps"
            folder.mkdir(parents=True, exist_ok=True)
            _run(
                [rsvg, "-w", str(size), "-h", str(size), str(scalable), "-o", str(folder / f"{TWEAKS_ICON_NAME}.png")],
                timeout=30,
            )
    if shutil.which("gtk-update-icon-cache"):
        _run(["gtk-update-icon-cache", "-f", "-t", str(hicolor)], timeout=30)


def _register_appmanager(deb_version: str, digest: str | None = None) -> None:
    """Registra/atualiza a entrada do Tweaks no installations.json do AppManager."""
    if not digest:
        digest = _sha256_file(TWEAKS_APP_PATH)
    stat_result = TWEAKS_APP_PATH.stat()
    # O AppManager usa microssegundos truncados (não arredondados); repetimos
    # a mesma fórmula para ele não precisar reescrever a entrada ao abrir.
    mtime_us = math.floor(stat_result.st_mtime * 1_000_000) / 1_000_000
    fingerprint = f"{stat_result.st_size}:{mtime_us:.6f}:{stat_result.st_ino}"
    upstream = _deb_upstream(deb_version) or deb_version
    data: dict = {}
    if TWEAKS_APPMANAGER_JSON.is_file():
        try:
            loaded = json.loads(TWEAKS_APPMANAGER_JSON.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            data = {}
    items = data.setdefault("installations", [])
    if not isinstance(items, list):
        raise TweaksError("O installations.json do AppManager está em formato inesperado.", 500)
    previous = next(
        (i for i in items if isinstance(i, dict) and i.get("installed_path") == str(TWEAKS_APP_PATH)),
        {},
    )
    now = int(time.time() * 1_000_000)
    entry = {
        "id": digest,
        "name": TWEAKS_APP_NAME,
        "mode": "portable",
        "source_checksum": digest,
        "source_path": str(TWEAKS_APP_PATH),
        "installed_path": str(TWEAKS_APP_PATH),
        "desktop_file": str(TWEAKS_DESKTOP),
        "icon_path": str(TWEAKS_ICON_PNG_256),
        "bin_symlink": str(TWEAKS_BIN_LINK),
        "installed_at": previous.get("installed_at") or now,
        "updated_at": now,
        "copy_index": 0,
        "version": upstream,
        "description": "Tweaks (GNOME): ajustes avançados do GNOME — fontes, temas, janelas, extensões.",
        "appstream_id": "org.gnome.tweaks",
        "appstream_checked": True,
        "apphub_id": "",
        "apphub_policy": "",
        "apphub_policy_customized": False,
        "apphub_developer": "",
        "apphub_developer_url": "",
        "apphub_page_url": "",
        "apphub_download_url": "",
        "flathub_id": "",
        "flathub_checked": True,
        "flathub_notice": False,
        "last_modified": "",
        "content_length": 0,
        "last_release_tag": "",
        "entry_exec": "gnome-tweaks",
        "is_terminal": False,
        "file_fingerprint": fingerprint,
        "original_name": "Tweaks",
        "original_commandline_args": "%U",
        "original_keywords": "gnome;ajustes;fontes;temas;extensoes;",
        "original_categories": "GNOME;GTK;Settings;DesktopSettings;",
        "original_icon_name": TWEAKS_ICON_NAME,
        "original_startup_wm_class": "gnome-tweaks",
        "original_update_link": "https://wiki.gnome.org/Apps/Tweaks",
        "original_web_page": "https://wiki.gnome.org/Apps/Tweaks",
        "prerelease_enabled": False,
        "updates_enabled": False,
        "autostart_enabled": False,
    }
    items[:] = [
        item
        for item in items
        if not (
            isinstance(item, dict)
            and item.get("installed_path") == str(TWEAKS_APP_PATH)
        )
        and not (isinstance(item, dict) and item.get("id") == digest)
    ]
    items.append(entry)
    TWEAKS_APPMANAGER_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = TWEAKS_APPMANAGER_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, TWEAKS_APPMANAGER_JSON)


def _smoke_env(tmp_dir: str) -> dict:
    """Ambiente do teste: extrai o AppImage em TMPDIR isolado (limpo depois)."""
    return dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1", TMPDIR=tmp_dir)


def _smoke_test_version(appimage: Path, upstream: str) -> None:
    TWEAKS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="smoke-version-", dir=str(TWEAKS_CACHE_DIR)) as tmp_dir:
        try:
            result = _run([str(appimage), "--version"], timeout=40, env=_smoke_env(tmp_dir))
        except TweaksError as exc:
            raise TweaksError(f"O AppImage novo não executou: {exc}", 502) from exc
    got = ((result.stdout or "") + " " + (result.stderr or "")).strip()
    if result.returncode != 0 or upstream not in got:
        raise TweaksError(
            "O AppImage novo falhou no teste de versão "
            f"(esperado {upstream}, obtido {got[-200:] or 'nada'}).",
            502,
        )


def _smoke_test_gui(appimage: Path) -> None:
    """Abre o app na sessão gráfica real por alguns segundos.

    Espera-se que ele continue aberto até o timeout (código 124). Se houvesse
    erro fatal de import/execução, o processo terminaria antes. O teste usa o
    barramento D-Bus real (e não um dbus-run-session): um barramento privado
    faria o xdg-desktop-portal particular montar o FUSE em
    /run/user/<uid>/doc e, ao encerrar, derrubar o portal de documentos do
    usuário — quebrando a abertura de Flatpaks como o Brave. Se o Tweaks já
    estiver aberto, o teste é omitido (o teste de versão já validou o pacote).
    Sem sessão gráfica (DISPLAY/WAYLAND_DISPLAY), também é omitido.
    """
    if os.environ.get("VESPER_STUDIO_SKIP_GUI_SMOKE") == "1":
        return
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    if _process_running(str(TWEAKS_APP_PATH)):
        return
    timeout_bin = shutil.which("timeout")
    if not timeout_bin:
        return
    TWEAKS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="smoke-gui-", dir=str(TWEAKS_CACHE_DIR)) as tmp_dir:
        command = [timeout_bin, "-k", "2", str(TWEAKS_GUI_SMOKE_SECONDS), str(appimage)]
        try:
            result = _run(command, timeout=TWEAKS_GUI_SMOKE_SECONDS + 20, env=_smoke_env(tmp_dir))
        except TweaksError as exc:
            raise TweaksError(f"O AppImage novo não passou no teste de abertura: {exc}", 502) from exc
    if result.returncode != 124:
        raise TweaksError(
            "O AppImage novo fechou sozinho no teste de abertura "
            f"(código {result.returncode}): {_output_tail(result, 300) or 'sem saída'}",
            502,
        )


def _build_appimage(
    deb_version: str,
    deb_url: str,
    tool: Path,
    workdir: Path,
) -> tuple[Path, Path]:
    """Baixa, extrai e monta o AppImage. Devolve (appimage, svg_do_appdir)."""
    upstream = _deb_upstream(deb_version)
    req = urllib.request.Request(deb_url, headers={"User-Agent": APP_ID})
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            deb_bytes = response.read()
    except Exception as exc:
        raise TweaksError(f"Não foi possível baixar o pacote do Tweaks: {exc}", 502) from exc
    members = dict(_tweaks_ar_members(deb_bytes))
    control_data = next((data for name, data in members.items() if name.startswith("control.tar")), None)
    data_bytes = next((data for name, data in members.items() if name.startswith("data.tar")), None)
    if not control_data or not data_bytes:
        raise TweaksError("O pacote .deb não contém control/data esperados.", 502)
    try:
        with tarfile.open(fileobj=io.BytesIO(control_data), mode="r:*") as tar:
            control_text = ""
            for member in tar.getmembers():
                if member.isfile() and Path(member.name).name == "control":
                    extracted = tar.extractfile(member)
                    if extracted is not None:
                        control_text = extracted.read().decode("utf-8", "replace")
                    break
    except (tarfile.TarError, OSError) as exc:
        raise TweaksError(f"Pacote .deb inválido (control.tar): {exc}", 502) from exc
    fields = _tweaks_control_fields(control_text)
    if fields.get("Package") != "gnome-tweaks":
        raise TweaksError("O pacote baixado não é o gnome-tweaks.", 502)
    if fields.get("Architecture") not in (None, "all"):
        raise TweaksError(
            f"O pacote gnome-tweaks baixado tem arquitetura {fields.get('Architecture')!r}; esperado 'all'.",
            502,
        )

    appdir = workdir / "AppDir"
    appdir.mkdir()
    try:
        with tarfile.open(fileobj=io.BytesIO(data_bytes), mode="r:*") as tar:
            try:
                tar.extractall(appdir, filter="data")
            except TypeError:  # Python sem o parâmetro filter
                tar.extractall(appdir)
    except (tarfile.TarError, OSError) as exc:
        raise TweaksError(f"Pacote .deb inválido (data.tar): {exc}", 502) from exc

    defs = appdir / "usr/lib/python3/dist-packages/gtweak/defs.py"
    desktop_src = appdir / "usr/share/applications/org.gnome.tweaks.desktop"
    icon_src = appdir / "usr/share/icons/hicolor/scalable/apps/org.gnome.tweaks.svg"
    schemas_dir = appdir / "usr/share/glib-2.0/schemas"
    if not defs.is_file() or not desktop_src.is_file() or not icon_src.is_file() or not schemas_dir.is_dir():
        raise TweaksError("O pacote gnome-tweaks não tem a estrutura esperada.", 502)
    defs.write_text(_patch_tweaks_defs(defs.read_text(encoding="utf-8"), upstream), encoding="utf-8")
    apprun = appdir / "AppRun"
    apprun.write_text(TWEAKS_APPRUN, encoding="utf-8")
    apprun.chmod(0o755)
    shutil.copyfile(desktop_src, appdir / "org.gnome.tweaks.desktop")
    shutil.copyfile(icon_src, appdir / "org.gnome.tweaks.svg")
    compiled = _run(["glib-compile-schemas", str(schemas_dir)], timeout=40)
    if compiled.returncode != 0:
        raise TweaksError("Falha ao compilar o schema do Tweaks: " + _output_tail(compiled, 300), 500)
    out = workdir / "GnomeTweaks.AppImage"
    build_env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1", ARCH="x86_64")
    build = _run([str(tool), "-n", str(appdir), str(out)], timeout=300, env=build_env)
    if build.returncode != 0 or not out.is_file():
        raise TweaksError(
            "Falha ao gerar o AppImage: " + (_output_tail(build, 400) or "erro desconhecido"),
            502,
        )
    return out, appdir / "org.gnome.tweaks.svg"


# ---------------------------------------------------------------------------
# Atualização / instalação
# ---------------------------------------------------------------------------


def tweaks_update(payload: dict | None = None) -> dict:
    """Baixa o gnome-tweaks mais novo do Debian, refaz o AppImage, testa e instala.

    payload.force=True refaz a instalação mesmo que a versão já esteja atualizada
    (útil para reinstalar ou testar o pipeline).
    """
    if DRY_RUN:
        raise TweaksError("A atualização do GNOME Tweaks está desabilitada no modo de teste.", 403)
    payload = payload if isinstance(payload, dict) else {}
    force = payload.get("force") is True

    status = tweaks_status(force=True)
    latest = str(status.get("latest_version") or "")
    if not latest:
        raise TweaksError(
            status.get("error") or "Não foi possível consultar a versão mais recente no Debian.",
            502,
        )
    if not force and status["installed"] and not status["update_available"]:
        return {
            "message": (
                f"GNOME Tweaks já está atualizado ({status['installed_version'] or latest}). "
                "Use Reinstalar se quiser reconstruir o AppImage mesmo assim."
            ),
            "status": tweaks_status(force=False),
        }

    deb_version, _deb_name, deb_url = _tweaks_latest_deb()
    upstream = _deb_upstream(deb_version)
    if shutil.which("glib-compile-schemas") is None:
        raise TweaksError("glib-compile-schemas não encontrado no sistema.", 500)
    missing = _tweaks_missing_deps()
    if missing:
        raise TweaksError(
            "O GNOME atual não tem as bibliotecas exigidas pelo novo GNOME Tweaks: "
            + ", ".join(sorted(set(missing)))
            + ". A atualização foi cancelada.",
            409,
        )
    tool = _tweaks_ensure_appimagetool()

    TWEAKS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # Limpa builds antigos que tenham sobrado de uma interrupção.
    for stale in TWEAKS_CACHE_DIR.glob("build-*"):
        if stale.is_dir():
            shutil.rmtree(stale, ignore_errors=True)

    with tempfile.TemporaryDirectory(prefix="build-", dir=str(TWEAKS_CACHE_DIR)) as tmp_dir:
        workdir = Path(tmp_dir)
        out, svg_source = _build_appimage(deb_version, deb_url, tool, workdir)
        _smoke_test_version(out, upstream)
        _smoke_test_gui(out)

        # Publica com rollback do AppImage anterior.
        TWEAKS_APP_PATH.parent.mkdir(parents=True, exist_ok=True)
        previous = TWEAKS_APP_PATH.with_name(".GnomeTweaks.previous")
        had_previous = TWEAKS_APP_PATH.is_file()
        if had_previous:
            shutil.copy2(TWEAKS_APP_PATH, previous)
        staging = TWEAKS_APP_PATH.with_name(".GnomeTweaks.new")
        shutil.copyfile(out, staging)
        staging.chmod(0o755)
        digest = _sha256_file(staging)
        os.replace(staging, TWEAKS_APP_PATH)

        try:
            _install_icons(svg_source)
            _write_desktop_file()
            if not TWEAKS_BIN_LINK.exists() and not TWEAKS_BIN_LINK.is_symlink():
                TWEAKS_BIN_LINK.parent.mkdir(parents=True, exist_ok=True)
                TWEAKS_BIN_LINK.symlink_to(TWEAKS_APP_PATH)
            # O registro no AppManager é a última etapa que pode falhar; assim
            # um rollback do binário nunca deixa o AppManager com SHA novo.
            state = _read_state()
            old_sha = state.get("sha256") if had_previous else ""
            _register_appmanager(deb_version, digest)
            state.update(
                deb_version=deb_version,
                upstream_version=upstream,
                sha256=digest,
                updated_at=datetime.datetime.now().isoformat(timespec="seconds"),
                latest_deb_version=deb_version,
                latest_checked_at=time.time(),
                last_action="reinstall" if force and had_previous else ("update" if had_previous else "install"),
                previous_sha256=old_sha,
            )
            _write_state(state)
            try:
                TWEAKS_VERSION_FILE.write_text(deb_version + "\n", encoding="utf-8")
            except OSError:
                pass
        except Exception as exc:
            # Qualquer falha depois de trocar o binário restaura o anterior.
            try:
                if had_previous and previous.is_file():
                    shutil.copy2(previous, TWEAKS_APP_PATH)
                elif not had_previous:
                    TWEAKS_APP_PATH.unlink(missing_ok=True)
                else:
                    TWEAKS_APP_PATH.unlink(missing_ok=True)
            except OSError:
                pass
            if isinstance(exc, TweaksError):
                raise TweaksError("Falha ao finalizar a instalação; versão anterior restaurada. " + str(exc), exc.status) from exc
            raise TweaksError(
                f"Falha ao finalizar a instalação; versão anterior restaurada: {exc}",
                500,
            ) from exc

    action = "reinstalado" if force and status["installed"] else ("atualizado" if status["installed"] else "instalado")
    return {
        "message": (
            f"GNOME Tweaks {action} para {deb_version} (AppImage reconstruído, testado e "
            "registrado no AppManager). Feche e reabra o Tweaks se ele estiver aberto; "
            "reinicie o AppManager se ele estiver aberto para recarregar os dados."
        ),
        "status": tweaks_status(force=False),
    }
