#!/usr/bin/env python3
"""Vesper Studio — backend local do webapp de temas e papéis de parede.

Servidor HTTP apenas em 127.0.0.1. Usa gsettings/dconf do usuário e XML nativo
de slideshow do GNOME. Não modifica nem apaga os arquivos de temas/wallpapers.
"""

from __future__ import annotations

import argparse
import ast
import functools
import filecmp
import hashlib
import io
import json
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
import threading
import time
import traceback
import xml.etree.ElementTree as ET
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import urllib.request
from urllib.parse import parse_qs, unquote, urlparse

# O módulo de atualização do GNOME Tweaks fica ao lado deste arquivo.
_APP_DIR = Path(__file__).resolve().parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))
import authorial_themes as authorial_manager  # noqa: E402
import theme_packages as packages
from child_env import external_env  # noqa: E402

APP_ID = "vesper-studio"
APP_TITLE = "Vesper"
VERSION = "0.2.17"

HOME = Path.home().resolve()
CACHE_HOME = Path(os.environ.get("XDG_CACHE_HOME") or (HOME / ".cache"))
APP_CACHE = CACHE_HOME / APP_ID
THUMB_CACHE = APP_CACHE / "thumbs"
STATE_HOME = Path(os.environ.get("XDG_STATE_HOME") or (HOME / ".local/state"))
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or (HOME / ".config"))
STATE_DIR = STATE_HOME / APP_ID
LIBRARY_CONFIG_FILE = CONFIG_HOME / APP_ID / "library.json"
LAYER_STATE_FILE = STATE_DIR / "libadwaita-layer.json"
GTK4_CONFIG_DIR = CONFIG_HOME / "gtk-4.0"

DEFAULT_ROTATION_XML = HOME / ".local/share/backgrounds/wallpaper-rotation.xml"
ROTATION_XML = Path(
    os.environ.get("VESPER_STUDIO_ROTATION_XML") or DEFAULT_ROTATION_XML
).expanduser()
BLUEFIN_DEFAULT_URI = "file:///var/lib/bluefin/backgrounds/current-bluefin.xml"
BLUEFIN_DEFAULT_PATH = Path("/var/lib/bluefin/backgrounds/current-bluefin.xml")
# Cópia normalizada do XML padrão do Bluefin (com declaração <?xml ...?>),
# necessária no GNOME Shell 51 — ver bluefin_default_usable_path().
BLUEFIN_FIXED_XML = HOME / ".local/share/backgrounds/bluefin-default.xml"
UNINSTALLER = HOME / ".local/bin" / f"{APP_ID}-uninstall"
DRY_RUN = os.environ.get("VESPER_STUDIO_DRY_RUN") == "1"
SHELL_USER_THEME_UUID = "user-theme@gnome-shell-extensions.gcampax.github.com"
SHELL_GRESOURCE = Path("/usr/share/gnome-shell/gnome-shell-theme.gresource")
SHELL_STOCK_RESOURCE = "/org/gnome/shell/theme/gnome-shell-dark.css"
# Cobertura mínima das classes do CSS do Shell atual para considerar um tema de
# Shell compatível. Temas feitos para a mesma versão do GNOME cobrem ~100%;
# temas antigos (ex.: Yaru de 2021 no GNOME Shell 51) ficam perto de 60%.
SHELL_COMPAT_THRESHOLD = 0.85

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".jxl", ".bmp"}
ALLOWED_IMAGE_ROOTS = [
    HOME,
    Path("/usr/share/backgrounds"),
    Path("/var/lib/bluefin/backgrounds"),
]
IMPORT_STATIC_DIR = HOME / "Imagens" / "Wallpapers" / "Imports"
IMPORT_LIVE_DIR = HOME / "Imagens" / "Live-Wallpapers" / "Imports"
LIBRARY_ROOTS = [
    HOME / "Imagens",
    HOME / "Pictures",
    IMPORT_STATIC_DIR,
    IMPORT_LIVE_DIR,
]
PICTURE_OPTIONS = ["zoom", "scaled", "stretched", "centered", "spanned", "wallpapered"]
COLOR_SCHEMES = [
    {"value": "default", "label": "Padrão do sistema"},
    {"value": "prefer-light", "label": "Claro"},
    {"value": "prefer-dark", "label": "Escuro"},
]
# Feed curado de temas e ícones. `gnome` lista as versões-maiores suportadas
# (verificadas sempre contra o GNOME Shell atual, antes de listar e antes de
# instalar). `asset_kind`: "local" (já no projeto), "release" (asset do último
# release do GitHub) ou "source" (zip do código da última tag).
THEME_ICON_FEED = [
    {
        "id": "adw-gtk3",
        "name": "adw-gtk3",
        "kind": "theme",
        "source": "GitHub · lassekongo83/adw-gtk3",
        "gnome": list(range(45, 52)),
        "url": "https://github.com/lassekongo83/adw-gtk3",
        "repo": "lassekongo83/adw-gtk3",
        "asset_kind": "release",
        "asset_prefix": "adw-gtk3v",
        "install_root": "themes",
        "install_name": "adw-gtk3",
        "thumb": "/static/theme-thumbs/adw-gtk3.svg",
        "provides": "GTK 3 (aplicativos legados)",
        "description": "Porte oficial do Adwaita para GTK 3; acompanha o GNOME atual.",
    },
    {
        "id": "catppuccin-mocha-blue",
        "name": "Catppuccin Mocha Azul",
        "kind": "theme",
        "source": "GitHub · catppuccin/gtk",
        "gnome": list(range(45, 52)),
        "url": "https://github.com/catppuccin/gtk",
        "repo": "catppuccin/gtk",
        "asset_kind": "release",
        "asset_prefix": "catppuccin-mocha-blue-standard",
        "install_root": "themes",
        "install_name": "catppuccin-mocha-blue-standard+default",
        "thumb": "/static/theme-thumbs/catppuccin-mocha-blue.svg",
        "provides": "GTK 4/libadwaita + GTK 3 (camada GTK 4 incluso)",
        "description": "Tema pastel escuro para apps modernos (libadwaita) e GTK 3.",
    },
    {
        "id": "kora",
        "name": "Kora",
        "kind": "icon",
        "source": "GitHub · bikass/kora",
        "gnome": list(range(45, 52)),
        "url": "https://github.com/bikass/kora",
        "repo": "bikass/kora",
        "asset_kind": "source",
        "source_subdir": "kora",
        "install_root": "icons",
        "install_name": "kora",
        "thumb": "/static/theme-thumbs/kora.svg",
        "provides": "Ícones",
        "description": "Pacote de ícones leve e consistente.",
    },
]

ACCENT_COLORS = [
    {"value": "slate", "label": "Ardósia", "hex": "#6f8396"},
    {"value": "blue", "label": "Azul", "hex": "#3584e4"},
    {"value": "teal", "label": "Verde-azulado", "hex": "#2190a4"},
    {"value": "green", "label": "Verde", "hex": "#3a944a"},
    {"value": "yellow", "label": "Amarelo", "hex": "#c88800"},
    {"value": "orange", "label": "Laranja", "hex": "#ed5b00"},
    {"value": "red", "label": "Vermelho", "hex": "#e62d42"},
    {"value": "pink", "label": "Rosa", "hex": "#d56199"},
    {"value": "purple", "label": "Roxo", "hex": "#9141ac"},
]
FACTORY_THEME = {
    "gtk_theme": "Adwaita",
    "shell_theme": "",
    "icon_theme": "Adwaita",
    "cursor_theme": "Adwaita",
    "color_scheme": "default",
    "accent_color": "slate",
}

# Papel de parede vivo: extensão Live Core embutida no webapp
# (fork renomeado do Hanabi, GPL-3.0, sem dependência do upstream).
HANABI_UUID = "live-core@vesper-studio"
HANABI_SCHEMA = "io.github.rgnldo.vesper.live-core"
HANABI_RENDERER_APP_ID = "io.github.rgnldo.VesperRenderer"
UPSTREAM_HANABI_UUID = "hanabi-extension@jeffshee.github.io"
EXTENSIONS_DIR = Path(
    os.environ.get("XDG_DATA_HOME") or (HOME / ".local/share")
) / "gnome-shell" / "extensions"
HANABI_DIR = EXTENSIONS_DIR / HANABI_UUID
LIVECORE_BUNDLE_DIR = Path(__file__).resolve().parent / "live-core" / HANABI_UUID

# Blur my Shell embutido: clone da extensão do sistema (GPL-3.0) com um preset
# capturado da configuração atual do dconf. A cópia do usuário substitui a do
# sistema no próximo login (mesmo UUID tem prioridade no diretório do usuário).
BLURMY_UUID = "blur-my-shell@aunetx"
BLURMY_DIR = EXTENSIONS_DIR / BLURMY_UUID
BLURMY_SYSTEM_DIR = Path("/usr/share/gnome-shell/extensions") / BLURMY_UUID
BLURMY_BUNDLE_ROOT = Path(__file__).resolve().parent / "blur-my-shell"
BLURMY_BUNDLE_DIR = BLURMY_BUNDLE_ROOT / BLURMY_UUID
BLURMY_PRESET = BLURMY_BUNDLE_ROOT / "preset.dconf"
BLURMY_DCONF_PATH = "/org/gnome/shell/extensions/blur-my-shell/"
USER_SCHEMAS_DIR = Path(
    os.environ.get("XDG_DATA_HOME") or (HOME / ".local/share")
) / "glib-2.0" / "schemas"
VIDEO_EXTS = {".mp4", ".webm", ".mkv", ".m4v", ".gif"}
LIVE_VIDEO_LIMIT = 200
# Baseline de renderização do Hanabi igual ao schema padrão (Conter).
# Mantém a rotação interna do Hanabi desligada.
HANABI_RENDER_DEFAULTS = {
    "content-fit": 1,
    "corner-radius": 30,
    "pause-on-maximize-or-fullscreen": 0,
    "show-on-lock-screen": True,
    "change-wallpaper": False,
    "change-wallpaper-interval": 15,
    "change-wallpaper-mode": 1,
    "pause-on-focus": False,
    "pause-on-mpris-playing": False,
    "pause-on-battery": 0,
}

STATIC_DIR = Path(__file__).resolve().parent / "static"
CSRF_TOKEN = secrets.token_urlsafe(32)
THUMB_LOCK = threading.Lock()
VIDEO_THUMB_LOCK = threading.Lock()
MUTATION_LOCK = threading.RLock()


class AppError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------------------
# Comandos e gsettings/dconf
# ---------------------------------------------------------------------------


def dry_run_blocks(args: list[str]) -> bool:
    """No modo de teste (DRY_RUN=1), bloqueia apenas escritas, não leituras."""
    if not DRY_RUN or len(args) < 2:
        return False
    if args[0] == "gsettings":
        return args[3 if args[1] == "--schemadir" and len(args) > 3 else 1] in {"set", "reset"}
    if args[0] == "dconf":
        return args[1] in {"write", "reset", "load", "update", "compile"}
    if args[0] == "gnome-extensions":
        return args[1] in {"enable", "disable"}
    return False


def run_cmd(args: list[str], check: bool = True, timeout: int = 20) -> subprocess.CompletedProcess:
    if dry_run_blocks(args):
        return subprocess.CompletedProcess(args, 0, "", "")
    try:
        # Ambiente limpo: filhos do sistema não podem herdar o LD_LIBRARY_PATH
        # do PyInstaller (ver child_env.py).
        res = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, env=external_env()
        )
    except FileNotFoundError as exc:
        raise AppError(f"Comando não encontrado: {args[0]}", 500) from exc
    except subprocess.TimeoutExpired as exc:
        raise AppError(f"Tempo esgotado ao executar {args[0]}.", 500) from exc
    if check and res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip()
        raise AppError(f"Falha ao executar {args[0]}: {detail}", 500)
    return res


def gvariant_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def parse_gvariant_string(raw: str | None) -> str:
    if raw is None:
        return ""
    raw = raw.strip()
    if not raw:
        return ""
    try:
        value = ast.literal_eval(raw)
        if isinstance(value, str):
            return value
    except (ValueError, SyntaxError):
        pass
    return raw.strip("'\"")


def parse_gvariant_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    raw = raw.strip()
    if raw.startswith("@as"):
        raw = raw[3:].strip()
    try:
        value = ast.literal_eval(raw)
        if isinstance(value, (list, tuple)):
            return [str(item) for item in value]
    except (ValueError, SyntaxError):
        pass
    return []


# Durante build_state(), cada schema é lido uma única vez com
# `gsettings list-recursively` em vez de um processo por chave.
_GSETTINGS_SNAPSHOT = threading.local()


def _snapshot_schema(schema: str) -> dict[str, str] | None:
    cache = getattr(_GSETTINGS_SNAPSHOT, "schemas", None)
    if cache is None:
        return None
    if schema not in cache:
        values: dict[str, str] = {}
        res = run_cmd(["gsettings", "list-recursively", schema], check=False)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                owner, _, rest = line.partition(" ")
                key, _, value = rest.partition(" ")
                if owner == schema and key:
                    values[key] = value.strip()
        cache[schema] = values if res.returncode == 0 else None
    return cache[schema]


class gsettings_snapshot:
    """Contexto de leitura: as consultas repetidas viram uma por schema."""

    def __enter__(self):
        self.outer = getattr(_GSETTINGS_SNAPSHOT, "schemas", None)
        if self.outer is None:
            _GSETTINGS_SNAPSHOT.schemas = {}
        return self

    def __exit__(self, *exc):
        if self.outer is None:
            _GSETTINGS_SNAPSHOT.schemas = None
        return False


def snapshot_memo(name: str, compute):
    """Reaproveita um resultado dentro do mesmo snapshot (uma requisição)."""
    cache = getattr(_GSETTINGS_SNAPSHOT, "schemas", None)
    if cache is None:
        return compute()
    key = ("memo", name)
    if key not in cache:
        cache[key] = compute()
    return cache[key]


def gsettings_get_string(schema: str, key: str) -> str:
    raw = gsettings_get_raw(schema, key)
    return parse_gvariant_string(raw) if raw else ""


def gsettings_set_string(schema: str, key: str, value: str) -> None:
    run_cmd(["gsettings", "set", schema, key, gvariant_quote(value)])


def gsettings_get_raw(schema: str, key: str) -> str:
    values = _snapshot_schema(schema)
    if values is not None and key in values:
        return values[key]
    res = run_cmd(["gsettings", "get", schema, key], check=False)
    if res.returncode != 0:
        return ""
    return res.stdout.strip()


def gsettings_get_bool(schema: str, key: str) -> bool:
    return gsettings_get_raw(schema, key) == "true"


def gsettings_get_int(schema: str, key: str) -> int:
    try:
        return int(gsettings_get_raw(schema, key))
    except ValueError:
        return 0


def gsettings_set_variant(schema: str, key: str, value: object) -> None:
    if isinstance(value, str):
        return gsettings_set_string(schema, key, value)
    if isinstance(value, bool):
        rendered = "true" if value else "false"
    else:
        rendered = str(value)
    run_cmd(["gsettings", "set", schema, key, rendered])


def shell_enabled_extensions() -> list[str]:
    return list(snapshot_memo("enabled-extensions", _shell_enabled_extensions))


def _shell_enabled_extensions() -> list[str]:
    # Sem dconf/gsettings (ambientes mínimos, CI) a lista fica vazia em vez de
    # derrubar a rota que só queria consultar o estado.
    enabled: list[str] = []
    try:
        raw = run_cmd(["dconf", "read", "/org/gnome/shell/enabled-extensions"], check=False).stdout
        enabled = parse_gvariant_list(raw)
    except AppError:
        enabled = []
    if not enabled:
        try:
            raw = run_cmd(["gsettings", "get", "org.gnome.shell", "enabled-extensions"], check=False).stdout
            enabled = parse_gvariant_list(raw)
        except AppError:
            enabled = []
    return enabled


def user_theme_enabled() -> bool:
    return SHELL_USER_THEME_UUID in shell_enabled_extensions()


def user_theme_schema_available() -> bool:
    """A extensão User Themes (e seu schema GSettings) está instalada?

    No GNOME OS puro ela não vem por padrão; sem o schema, qualquer
    gsettings set em org.gnome.shell.extensions.user-theme falharia.
    """
    def compute() -> bool:
        res = run_cmd(["gsettings", "list-schemas"], check=False, timeout=10)
        return res.returncode == 0 and "org.gnome.shell.extensions.user-theme" in res.stdout.split()
    return snapshot_memo("user-theme-schema", compute)


def ensure_user_theme_enabled() -> bool:
    """Ativa a User Themes; devolve False se o GNOME recusar."""
    if DRY_RUN or user_theme_enabled():
        return True
    result = run_cmd(["gnome-extensions", "enable", SHELL_USER_THEME_UUID], check=False)
    return result.returncode == 0


# ---------------------------------------------------------------------------
# Descoberta de temas instalados
# ---------------------------------------------------------------------------


def dedupe_entries(entries: list[dict]) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for entry in entries:
        name = entry["name"]
        if name in seen:
            continue
        seen.add(name)
        result.append(entry)
    return sorted(result, key=lambda item: item["name"].casefold())


def css_class_names(css_text: str) -> set[str]:
    """Extrai os nomes de classes CSS (`.classe`) de um stylesheet."""
    css_text = re.sub(r"/\*.*?\*/", " ", css_text, flags=re.S)
    return set(re.findall(r"\.([A-Za-z_][\w-]*)", css_text))


@functools.lru_cache(maxsize=1)
def shell_version_info() -> dict:
    """Retorna a versão do GNOME Shell em execução (ex.: '51.2')."""
    raw = ""
    try:
        res = subprocess.run(
            ["gnome-shell", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            env=external_env(),
        )
        # Saída de erro (ex.: símbolo ausente por LD_LIBRARY_PATH) não é versão.
        raw = (res.stdout or "").strip() if res.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        raw = ""
    match = re.search(r"(\d+)(?:\.(\d+))?", raw)
    return {
        "display": match.group(0) if match else "",
        "major": int(match.group(1)) if match else None,
    }


@functools.lru_cache(maxsize=1)
def shell_stock_classes() -> frozenset[str] | None:
    """Classes CSS do tema padrão do GNOME Shell instalado (fonte de verdade)."""
    if not SHELL_GRESOURCE.is_file():
        return None
    try:
        res = subprocess.run(
            ["gresource", "extract", str(SHELL_GRESOURCE), SHELL_STOCK_RESOURCE],
            capture_output=True,
            text=True,
            timeout=15,
            env=external_env(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    classes = css_class_names(res.stdout)
    return frozenset(classes) if classes else None


def _declares_shell_major(theme_dir: Path, major: int | None) -> bool:
    """Procura declaração textual de suporte ao GNOME Shell atual no tema."""
    if not major:
        return False
    pattern = re.compile(rf"(?:GNOME\s+Shell|GNOME|Shell)\s*{major}\b", re.I)
    for name in ("README.md", "README", "USAGE.md", "index.theme"):
        candidate = theme_dir / name
        try:
            if not candidate.is_file() or candidate.stat().st_size > 512_000:
                continue
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if pattern.search(text):
            return True
    return False


def shell_theme_compatibility(theme_dir: Path) -> dict:
    """Classifica um tema de Shell comparando o CSS com o tema atual do GNOME.

    O GNOME Shell não expõe uma API de compatibilidade; a comparação da
    cobertura das classes CSS do tema padrão detecta stylesheets de versões
    antigas (que quebram ou ficam incompletos no Shell atual).
    """
    css_path = theme_dir / "gnome-shell" / "gnome-shell.css"
    try:
        css_text = css_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {
            "compatible": False,
            "coverage": None,
            "reason": "CSS do tema não pôde ser lido.",
        }

    version = shell_version_info()
    label = version["display"] or "atual"
    stock = shell_stock_classes()
    if stock:
        coverage = len(css_class_names(css_text) & stock) / len(stock)
        percent = round(coverage * 100)
        if coverage >= SHELL_COMPAT_THRESHOLD:
            return {
                "compatible": True,
                "coverage": percent,
                "reason": f"Compatível com GNOME Shell {label} ({percent}% dos estilos atuais).",
            }
        return {
            "compatible": False,
            "coverage": percent,
            "reason": (
                f"Incompatível com GNOME Shell {label}: o CSS do tema cobre {percent}% dos "
                f"estilos atuais (mínimo {round(SHELL_COMPAT_THRESHOLD * 100)}%)."
            ),
        }

    # Sem o recurso do tema padrão no sistema, usa a declaração do próprio tema.
    if _declares_shell_major(theme_dir, version["major"]):
        return {
            "compatible": True,
            "coverage": None,
            "reason": f"Compatível declarada com GNOME Shell {label}.",
        }
    return {
        "compatible": False,
        "coverage": None,
        "reason": f"Compatibilidade com GNOME Shell {label} não verificada.",
    }


GTK_CSS_CHECK_JS = r"""
imports.gi.versions.Gtk = '4.0';
const {Gtk} = imports.gi;
const result = [];
for (const path of ARGV) {
  const provider = new Gtk.CssProvider();
  let count = 0;
  let first = null;
  provider.connect('parsing-error', (p, section, error) => {
    count++;
    if (!first)
      first = [section.get_start_location().lines + 1, error.message];
  });
  let fatal = null;
  try { provider.load_from_path(path); } catch (e) { fatal = String(e); }
  result.push({path, count, first, fatal});
}
print(JSON.stringify({
  version: `${Gtk.get_major_version()}.${Gtk.get_minor_version()}.${Gtk.get_micro_version()}`,
  result,
}));
"""


def _gtk_css_fingerprint(theme_dir: Path) -> tuple:
    try:
        paths = sorted((theme_dir / "gtk-4.0").rglob("*.css"))
    except OSError:
        return ()
    entries = []
    for path in paths[:2000]:
        try:
            if path.is_file():
                info = path.stat()
                entries.append((str(path.relative_to(theme_dir)), info.st_mtime_ns, info.st_size))
        except OSError:
            continue
    return tuple(entries)


@functools.lru_cache(maxsize=128)
def _gtk_css_parse_theme(theme_dir_text: str, stamp: tuple, with_layer: bool) -> tuple[str, tuple, str]:
    """Analisa o CSS com o parser do GTK 4 instalado, sem aplicar o tema."""
    theme_dir = Path(theme_dir_text)
    gtk_dir = theme_dir / "gtk-4.0"
    gjs = shutil.which("gjs")
    if not gjs:
        return "", (), "gjs não está disponível para validar o CSS GTK 4."
    temp = tempfile.TemporaryDirectory(prefix="vesper-gtk-css-")
    try:
        checks: list[tuple[str, str]] = []
        layer = Path(temp.name)
        if with_layer:
            # Reproduz os links criados em ~/.config/gtk-4.0. Um @import que
            # só funciona na pasta original quebraria os aplicativos depois.
            for name in ("gtk.css", "gtk-dark.css", "assets"):
                source_name = (
                    "libadwaita.css"
                    if name in {"gtk.css", "gtk-dark.css"} and (gtk_dir / "libadwaita.css").is_file()
                    else name
                )
                source = gtk_dir / source_name
                if source.exists() or source.is_symlink():
                    (layer / name).symlink_to(source)
            base = layer
        else:
            base = gtk_dir
        for name in ("gtk.css", "gtk-dark.css"):
            path = base / name
            if path.exists() or path.is_symlink():
                checks.append((name, str(path)))
        if not checks:
            return "", (), "O tema não tem a folha de estilo gtk-4.0/gtk.css."
        try:
            res = subprocess.run(
                [gjs, "-c", GTK_CSS_CHECK_JS, *[path for _, path in checks]],
                capture_output=True, text=True, timeout=20, env=external_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return "", (), f"não foi possível executar o validador do GTK ({exc})."
        lines = [line for line in (res.stdout or "").splitlines() if line.strip()]
        if res.returncode != 0 or not lines:
            return "", (), "o validador do GTK não respondeu corretamente."
        try:
            data = json.loads(lines[-1])
            rows = data["result"]
            assert len(rows) == len(checks)
        except (ValueError, KeyError, TypeError, AssertionError):
            return "", (), "resposta inválida do validador do GTK."
        issues = []
        for (label, _), row in zip(checks, rows):
            if row.get("fatal"):
                issues.append((label, 1, 0, str(row["fatal"])[:200]))
            elif int(row.get("count") or 0):
                first = row.get("first") or [0, "erro de sintaxe"]
                issues.append((label, int(row["count"]), int(first[0]), str(first[1])[:200]))
        return str(data.get("version") or ""), tuple(issues), ""
    finally:
        temp.cleanup()


def gtk_css_compatibility(theme_dir: Path) -> dict:
    """Classifica o tema GTK 4 pelo parser da versão do GTK instalada.

    Erros de sintaxe, cores inválidas ou imports que não funcionam na camada
    de ~/.config/gtk-4.0 indicam um tema incompatível; ele não deve ser
    oferecido em Aparência nem aplicado. Sem validador disponível, recusa.
    """
    gtk_dir = theme_dir / "gtk-4.0"
    if not (gtk_dir / "gtk.css").is_file():
        return {
            "compatible": False,
            "css_errors": None,
            "reason": "O tema não tem a camada GTK 4 (gtk-4.0/gtk.css).",
        }
    try:
        key = str(theme_dir.resolve())
        # Temas com instalador próprio (curados) usam o script; os demais são
        # aplicados por links em ~/.config/gtk-4.0 e são testados como tal.
        with_layer = not libadwaita_layer_available(theme_dir)
        version, issues, error = _gtk_css_parse_theme(
            key, _gtk_css_fingerprint(theme_dir), with_layer
        )
    except OSError as exc:
        return {
            "compatible": False,
            "css_errors": None,
            "reason": f"Não foi possível ler o CSS GTK 4: {exc}",
        }
    if error:
        return {
            "compatible": False,
            "css_errors": None,
            "reason": f"CSS GTK 4 não validado: {error}",
        }
    if issues:
        total = sum(item[1] for item in issues)
        label, _count, line, message = issues[0]
        where = f"{label}, linha {line}" if line else label
        return {
            "compatible": False,
            "css_errors": total,
            "reason": (
                f"Incompatível com GTK {version or '4'}: {total} erro(s) de CSS em "
                f"{where} — {message}"
            ),
        }
    return {
        "compatible": True,
        "css_errors": 0,
        "reason": f"CSS GTK 4 validado com o GTK {version or 'instalado'}.",
    }


def theme_search_dirs() -> list[tuple[Path, str]]:
    dirs: list[tuple[Path, str]] = []
    for base, source in [(HOME / ".themes", "Usuário"), (authorial_manager.INSTALL_DIR, "Usuário")]:
        if base.is_dir():
            dirs.append((base, source))
    for base in ["/usr/local/share/themes", "/usr/share/themes"]:
        path = Path(base)
        if path.is_dir():
            dirs.append((path, "Sistema"))
    return dirs


def icon_search_dirs() -> list[tuple[Path, str]]:
    dirs: list[tuple[Path, str]] = []
    data_home = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share")
    for base, source in [(HOME / ".icons", "Usuário"), (data_home / "icons", "Usuário")]:
        if base.is_dir():
            dirs.append((base, source))
    for base in ["/usr/local/share/icons", "/usr/share/icons"]:
        path = Path(base)
        if path.is_dir():
            dirs.append((path, "Sistema"))
    return dirs


def cursor_png(data: bytes) -> bytes:
    """Decode the first Xcursor frame nearest 48 px (premultiplied ARGB)."""
    from PIL import Image
    magic, offset, _, count = struct.unpack_from("<4sIII", data)
    if magic != b"Xcur" or count > 4096:
        raise ValueError("Xcursor inválido")
    frames = [struct.unpack_from("<III", data, offset + i * 12) for i in range(count)]
    _, _, start = min((f for f in frames if f[0] == 0xfffd0002),
                      key=lambda f: abs(f[1] - 48))
    header, _, _, _, width, height = struct.unpack_from("<6I", data, start)
    if not (1 <= width <= 512 and 1 <= height <= 512 and header >= 36):
        raise ValueError("Dimensões inválidas")
    image = Image.frombytes("RGBA", (width, height), data[start + header:], "raw", "BGRa")
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def theme_sample(kind: str, name: str, slot: str = "main") -> tuple[bytes, str] | None:
    if kind not in ("icons", "cursors") or not name or name.startswith(".") or "/" in name or "\0" in name:
        return None
    if slot not in ("main", "left", "right"):
        return None
    if kind == "cursors":
        files = {
            "main": ["cursors/left_ptr", "cursors/default", "cursors/arrow"],
            "left": ["cursors/hand2", "cursors/pointer"],
            "right": ["cursors/xterm", "cursors/text"],
        }[slot]
    else:
        files = []
        candidates = {
            "main": (("places", "folder"), ("apps", "system-file-manager"), ("panel", "phone-battery-full")),
            "left": (("places", "user-home"), ("places", "folder-music"), ("panel", "network-wireless-signal-excellent")),
            "right": (("places", "folder-pictures"), ("places", "user-trash"), ("panel", "audio-volume-high")),
        }
        for context, icon in candidates[slot]:
            for size in ("scalable", "48x48", "64x64", "48", "32x32", "24x24", "16x16"):
                for folder in (f"{size}/{context}", f"{context}/{size}"):
                    files.extend(f"{folder}/{icon}.{ext}" for ext in ("svg", "png"))
    for base, _ in icon_search_dirs():
        root = base / name
        if not root.is_dir():
            continue
        for relative in files:
            try:
                path = (root / relative).resolve()
                if not path.is_relative_to(base.resolve()) or not path.is_file():
                    continue
                if path.stat().st_size > 4_194_304:
                    continue
                data = path.read_bytes()
                if kind == "cursors":
                    return cursor_png(data), "image/png"
                if path.suffix in (".png", ".svg"):
                    return data, "image/png" if path.suffix == ".png" else "image/svg+xml"
            except (OSError, ValueError, struct.error, RuntimeError):
                continue
    return None


def libadwaita_layer_available(theme_dir: Path) -> bool:
    """Indica se o tema traz a camada GTK 4/libadwaita e o instalador próprio."""
    return (
        (theme_dir / "install-gtk.sh").is_file()
        and (theme_dir / "gtk-4.0" / "libadwaita.css").is_file()
        and (theme_dir / "gtk-4.0" / "assets").is_dir()
    )


def gtk4_layer_available(theme_dir: Path) -> bool:
    """Camada GTK 4 aplicável aos apps modernos (libadwaita).

    Qualquer tema com gtk-4.0/gtk.css pode virar a folha de estilo do usuário
    em ~/.config/gtk-4.0; temas com instalador próprio (libadwaita.css) usam o
    script dedicado.
    """
    return (
        libadwaita_layer_available(theme_dir)
        or (theme_dir / "gtk-4.0" / "gtk.css").is_file()
    )


def _read_layer_record() -> dict | None:
    try:
        data = json.loads(LAYER_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_layer_record(theme_dir: Path) -> None:
    if DRY_RUN:
        return
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = LAYER_STATE_FILE.with_name(f".{LAYER_STATE_FILE.name}.{os.getpid()}.tmp")
        tmp.write_text(
            json.dumps({"installed": True, "theme": theme_dir.name, "path": str(theme_dir)}),
            encoding="utf-8",
        )
        os.replace(tmp, LAYER_STATE_FILE)
    except OSError:
        pass


def _clear_layer_record() -> None:
    if DRY_RUN:
        return
    try:
        LAYER_STATE_FILE.unlink()
    except OSError:
        pass


def _layer_symlink_theme() -> Path | None:
    """Detecta a camada instalada pelos links criados em ~/.config/gtk-4.0."""
    for name in ("gtk.css", "gtk-dark.css"):
        candidate = GTK4_CONFIG_DIR / name
        try:
            if not candidate.is_symlink():
                continue
            target = candidate.resolve()
        except OSError:
            continue
        theme_dir = target.parent.parent
        if (
            target.name in {"libadwaita.css", "gtk.css", "gtk-dark.css"}
            and target.parent.name == "gtk-4.0"
            and gtk4_layer_available(theme_dir)
        ):
            return theme_dir
    return None


def active_layer_theme() -> Path | None:
    """Tema cuja camada GTK 4/libadwaita está ativa (ou None)."""
    record = _read_layer_record()
    if record and record.get("installed") and record.get("path"):
        theme_dir = Path(str(record["path"]))
        gtk_css = GTK4_CONFIG_DIR / "gtk.css"
        if gtk4_layer_available(theme_dir) and (gtk_css.exists() or gtk_css.is_symlink()):
            if gtk_css.is_symlink():
                try:
                    if gtk_css.resolve().parent == (theme_dir / "gtk-4.0").resolve():
                        return theme_dir
                except OSError:
                    pass
            elif libadwaita_layer_available(theme_dir):
                return theme_dir
    return _layer_symlink_theme()


def layer_status() -> dict:
    active = active_layer_theme()
    return {
        "installed": active is not None,
        "theme": active.name if active else "",
        "config_dir": str(GTK4_CONFIG_DIR),
    }


LAYER_LINK_ENTRIES = ("gtk.css", "gtk-dark.css", "assets")


def _run_layer_links(theme_dir: Path, action: str) -> None:
    """Instala/remove a camada GTK 4 de temas sem instalador próprio.

    Cria links em ~/.config/gtk-4.0 apontando para o gtk-4.0 do tema. Arquivos
    pré-existentes do usuário são preservados como *.layer-backup e devolvidos
    na remoção.
    """
    if DRY_RUN:
        return
    verb = "instalar" if action == "install" else "remover"
    source_dir = theme_dir / "gtk-4.0"
    GTK4_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    for name in LAYER_LINK_ENTRIES:
        destination = GTK4_CONFIG_DIR / name
        backup = GTK4_CONFIG_DIR / f"{name}.layer-backup"
        try:
            if action == "install":
                source_name = (
                    "libadwaita.css"
                    if name in {"gtk.css", "gtk-dark.css"} and (source_dir / "libadwaita.css").is_file()
                    else name
                )
                source = source_dir / source_name
                if not source.exists():
                    continue
                if destination.is_symlink():
                    try:
                        resolved = destination.resolve()
                        own = resolved.parent.parent == theme_dir.resolve()
                    except OSError:
                        own = False
                    if own or backup.exists() or backup.is_symlink():
                        destination.unlink()
                    else:
                        # Link próprio do usuário: preserva como backup, igual
                        # aos arquivos regulares.
                        destination.rename(backup)
                elif destination.exists():
                    if not backup.exists():
                        destination.rename(backup)
                    else:
                        raise AppError(
                            f"Já existe um ajuste próprio de {name} em {GTK4_CONFIG_DIR}; "
                            "remova-o manualmente antes de ativar a camada.",
                            409,
                        )
                destination.symlink_to(source)
            else:
                if destination.is_symlink():
                    try:
                        resolved = destination.resolve()
                        if resolved.parent.parent == theme_dir.resolve():
                            destination.unlink()
                    except OSError:
                        destination.unlink()
                if backup.exists() or backup.is_symlink():
                    backup.rename(destination)
        except OSError as exc:
            raise AppError(f"Falha ao {verb} a camada GTK 4 de {theme_dir.name}: {exc}", 500)


def _run_layer_script(theme_dir: Path, action: str) -> None:
    if libadwaita_layer_available(theme_dir):
        script = theme_dir / "install-gtk.sh"
        if DRY_RUN:
            return
        flag = "--link" if action == "install" else "--uninstall"
        verb = "instalar" if action == "install" else "remover"
        try:
            res = subprocess.run(
                ["bash", str(script), flag],
                cwd=str(theme_dir),
                capture_output=True,
                text=True,
                timeout=60,
                env=external_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AppError(f"Falha ao {verb} a camada libadwaita de {theme_dir.name}: {exc}", 500)
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip()[-500:]
            raise AppError(
                f"Falha ao {verb} a camada libadwaita de {theme_dir.name}: {detail}",
                500,
            )
        return
    if gtk4_layer_available(theme_dir):
        _run_layer_links(theme_dir, action)
        return
    raise AppError(
        f"O tema {theme_dir.name} não tem a camada GTK 4 (gtk-4.0/gtk.css).",
        400,
    )


def sync_libadwaita_layer(target_theme: Path | None) -> dict:
    """Instala/remove a camada GTK 4/libadwaita do tema selecionado."""
    current = active_layer_theme()
    info = {
        "installed": current.name if current else "",
        "removed": "",
        "installed_now": "",
        "changed": False,
    }
    same = bool(current and target_theme and current.resolve() == target_theme.resolve())
    if same:
        return info
    if target_theme:
        compat = gtk_css_compatibility(target_theme)
        if not compat["compatible"]:
            raise AppError(
                f"A camada GTK 4 de {target_theme.name} não foi ativada: {compat['reason']} "
                "O tema atual foi preservado.",
                409,
            )
    info["changed"] = True
    if DRY_RUN:
        info["removed"] = current.name if current else ""
        info["installed"] = target_theme.name if target_theme else ""
        info["installed_now"] = target_theme.name if target_theme else ""
        return info
    if current:
        _run_layer_script(current, "uninstall")
        _clear_layer_record()
        info["removed"] = current.name
        info["installed"] = ""
    if target_theme:
        _run_layer_script(target_theme, "install")
        _write_layer_record(target_theme)
        info["installed"] = target_theme.name
        info["installed_now"] = target_theme.name
    return info


def scan_themes() -> dict:
    gtk: list[dict] = [
        {"name": "Adwaita", "source": "Integrado", "path": ""},
        {"name": "Adwaita-dark", "source": "Integrado", "path": ""},
    ]
    gtk_incompatible: list[dict] = []
    shell: list[dict] = []
    shell_incompatible: list[dict] = []
    for base, source in theme_search_dirs():
        try:
            children = list(base.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            # Temas só com GTK 3 (legado, ex.: Default/Emacs do sistema) ficam
            # de fora da lista: o GNOME atual usa GTK 4/libadwaita e o Shell,
            # que não são afetados por eles. Só temas com camada GTK 4 entram.
            if (child / "gtk-4.0").is_dir():
                compat = gtk_css_compatibility(child)
                entry = {"name": child.name, "source": source, "path": str(child), **compat}
                if compat["compatible"]:
                    gtk.append(entry)
                else:
                    gtk_incompatible.append(entry)
            if (child / "gnome-shell" / "gnome-shell.css").is_file():
                compat = shell_theme_compatibility(child)
                entry = {
                    "name": child.name,
                    "source": source,
                    "path": str(child),
                    **compat,
                }
                if compat["compatible"]:
                    shell.append(entry)
                else:
                    shell_incompatible.append(entry)

    icons: list[dict] = [{"name": "Adwaita", "source": "Integrado", "path": ""}]
    cursors: list[dict] = [{"name": "Adwaita", "source": "Integrado", "path": ""}]
    for base, source in icon_search_dirs():
        try:
            children = list(base.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir() or child.name in {"hicolor", "locolor"}:
                continue
            if (child / "index.theme").is_file():
                icons.append({"name": child.name, "source": source, "path": str(child)})
            if (child / "cursors").is_dir():
                cursors.append({"name": child.name, "source": source, "path": str(child)})

    gtk = dedupe_entries(gtk)
    gtk_incompatible = dedupe_entries(gtk_incompatible)
    shell = dedupe_entries(shell)
    shell_incompatible = dedupe_entries(shell_incompatible)
    gtk_names = {entry["name"] for entry in gtk}
    for entry in shell:
        path = entry.get("path") or ""
        entry["bundled_gtk"] = entry["name"] in gtk_names
        entry["libadwaita_layer"] = bool(path) and gtk4_layer_available(Path(path))
    for entry in gtk:
        path = entry.get("path") or ""
        entry["libadwaita_layer"] = bool(path) and gtk4_layer_available(Path(path))

    return {
        "gtk": gtk,
        "gtk_incompatible": gtk_incompatible,
        "shell": shell,
        "shell_incompatible": shell_incompatible,
        "shell_version": shell_version_info()["display"],
        "shell_compat_threshold": round(SHELL_COMPAT_THRESHOLD * 100),
        "libadwaita_layer": layer_status(),
        "user_theme_available": user_theme_schema_available(),
        "icons": dedupe_entries(icons),
        "cursors": dedupe_entries(cursors),
        "color_schemes": COLOR_SCHEMES,
        "accent_colors": ACCENT_COLORS,
    }


def current_theme() -> dict:
    return {
        "gtk_theme": gsettings_get_string("org.gnome.desktop.interface", "gtk-theme"),
        "shell_theme": gsettings_get_string("org.gnome.shell.extensions.user-theme", "name"),
        "icon_theme": gsettings_get_string("org.gnome.desktop.interface", "icon-theme"),
        "cursor_theme": gsettings_get_string("org.gnome.desktop.interface", "cursor-theme"),
        "color_scheme": gsettings_get_string("org.gnome.desktop.interface", "color-scheme"),
        "accent_color": gsettings_get_string("org.gnome.desktop.interface", "accent-color"),
    }


# ---------------------------------------------------------------------------
# Seleção segura de pastas externas à aplicação
# ---------------------------------------------------------------------------


def browse_home_dirs(raw_path: str = "") -> dict:
    home_real = HOME.resolve()
    if not isinstance(raw_path, str) or not raw_path:
        current = home_real
    else:
        if "\x00" in raw_path or len(raw_path) > 4096:
            raise AppError("Caminho inválido.")
        current = Path(raw_path).expanduser().resolve()
    if not current.is_dir():
        raise AppError("Pasta não encontrada.")
    if not within_root(current, home_real):
        raise AppError("Somente pastas dentro da pasta pessoal podem ser selecionadas.")
    entries = []
    try:
        with os.scandir(current) as scan:
            for entry in sorted(scan, key=lambda item: item.name.casefold())[:400]:
                if entry.is_dir(follow_symlinks=False):
                    entries.append({"name": entry.name, "path": str(Path(entry.path).resolve())})
    except OSError as exc:
        raise AppError(f"Não foi possível listar a pasta: {exc}", 500)
    parent = str(current.parent) if current != home_real else None
    return {"path": str(current), "parent": parent, "dirs": entries}


# ---------------------------------------------------------------------------
# Bibliotecas configuráveis de wallpapers
# ---------------------------------------------------------------------------


def library_config_defaults() -> dict:
    # Do not treat every personal picture/video as a wallpaper. Use dedicated
    # existing directories only; an empty library stays empty until selected.
    return {
        "static_folders": normalize_library_folders([
            str(HOME / "Imagens/Wallpapers"), str(HOME / "Pictures/Wallpapers"),
        ], strict=False),
        "live_folders": normalize_library_folders([
            str(HOME / "Imagens/Live-Wallpapers"),
            str(HOME / "Pictures/Live-Wallpapers"),
            str(HOME / "Imagens/Wallpapers/Aura"),
        ], strict=False),
    }


def normalize_library_folders(value: list, *, strict: bool) -> list[str]:
    folders = []
    for raw in value:
        if not isinstance(raw, str) or not raw.strip():
            if strict:
                raise AppError("Informe um caminho de pasta válido.")
            continue
        try:
            path = Path(raw).expanduser().resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            if strict:
                raise AppError(f"Pasta não encontrada: {raw}")
            continue
        if not path.is_dir() or not within_root(path, HOME):
            if strict:
                raise AppError("Configure somente pastas existentes dentro da pasta pessoal.")
            continue
        if str(path) not in folders:
            folders.append(str(path))
    return folders


def read_library_config() -> dict:
    defaults = library_config_defaults()
    try:
        data = json.loads(LIBRARY_CONFIG_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return defaults
    except (OSError, json.JSONDecodeError):
        return defaults
    result = {"static_folders": [], "live_folders": []}
    for field in ("static_folders", "live_folders"):
        value = data.get(field, defaults[field])
        if not isinstance(value, list):
            value = defaults[field]
        # Never broaden a saved selection if it is empty or no longer exists.
        result[field] = normalize_library_folders(value, strict=False)
    return result


def save_library_config(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    if not any(field in payload for field in ("static_folders", "live_folders")):
        raise AppError("Nenhuma biblioteca foi informada.")
    # A change to live folders must not be blocked by the static defaults (or
    # vice versa). Validate only the fields explicitly changed by the client.
    config = read_library_config()
    for field in ("static_folders", "live_folders"):
        if field not in payload:
            continue
        value = payload[field]
        if not isinstance(value, list):
            raise AppError(f"Lista inválida para {field}.")
        config[field] = normalize_library_folders(value, strict=True)
    LIBRARY_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="library.", suffix=".json.tmp", dir=str(LIBRARY_CONFIG_FILE.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(config, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, LIBRARY_CONFIG_FILE)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    return {"ok": True, "message": "Pastas de pesquisa atualizadas.", "state": build_state()}


# ---------------------------------------------------------------------------
# Wallpapers: leitura e escrita de XML
# ---------------------------------------------------------------------------


def within_root(path: Path, root: Path) -> bool:
    try:
        return path == root or root in path.parents
    except ValueError:
        return False


def safe_image_file(raw_path: str | None) -> Path | None:
    if not raw_path or not isinstance(raw_path, str):
        return None
    try:
        candidate = Path(raw_path)
    except (TypeError, ValueError):
        return None
    if not candidate.is_absolute():
        return None
    try:
        resolved = candidate.resolve(strict=True)
        if not resolved.is_file():
            return None
        file_size = resolved.stat().st_size
    except (OSError, RuntimeError):
        return None
    if file_size <= 0 or resolved.suffix.lower() not in IMAGE_EXTS:
        return None
    for root in ALLOWED_IMAGE_ROOTS:
        try:
            if within_root(resolved, root.resolve()):
                return resolved
        except OSError:
            continue
    return None


def parse_rotation_xml(path: Path) -> dict:
    info: dict = {
        "path": str(path),
        "exists": path.is_file(),
        "error": None,
        "items": [],
        "transition": 5.0,
        "starttime": None,
        "modified": None,
        "total_seconds": 0.0,
    }
    if not path.is_file():
        return info
    info["modified"] = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except (ET.ParseError, OSError) as exc:
        info["error"] = f"Não foi possível ler o XML: {exc}"
        return info

    start = root.find("starttime")
    starttime_parts: dict[str, int] = {}
    if start is not None:
        for tag in ("year", "month", "day", "hour", "minute", "second"):
            text = (start.findtext(tag) or "").strip()
            if text:
                try:
                    starttime_parts[tag] = int(float(text))
                except ValueError:
                    pass
        if len(starttime_parts) == 6:
            info["starttime"] = starttime_parts

    transition_value = None
    for child in root:
        if child.tag == "static":
            file_text = (child.findtext("file") or "").strip()
            duration_text = (child.findtext("duration") or "1800").strip()
            try:
                duration = float(duration_text)
            except ValueError:
                duration = 1800.0
            if not file_text:
                continue
            file_path = Path(file_text)
            if not file_path.is_absolute():
                file_path = (Path("/usr/share/backgrounds") / file_text).resolve()
            info["items"].append(
                {
                    "file": str(file_path),
                    "duration": round(max(1.0, duration), 3),
                    "exists": file_path.is_file(),
                }
            )
        elif child.tag == "transition" and transition_value is None:
            duration_text = (child.findtext("duration") or "").strip()
            try:
                transition_value = float(duration_text)
            except ValueError:
                pass
    if transition_value is not None:
        info["transition"] = round(max(0.0, min(60.0, transition_value)), 3)

    n = len(info["items"])
    if n:
        if transition_value is None:
            info["transition"] = 0.0
        info["total_seconds"] = round(
            sum(item["duration"] for item in info["items"]) + n * info["transition"], 3
        )
    return info


def rotation_active_index(rotation: dict) -> int | None:
    items = rotation.get("items") or []
    if not items:
        return None
    transition = float(rotation.get("transition") or 0.0)
    total = sum(item["duration"] + transition for item in items)
    if total <= 0:
        return 0
    start_parts = rotation.get("starttime")
    try:
        if start_parts:
            start = datetime(
                start_parts["year"],
                start_parts["month"],
                start_parts["day"],
                start_parts["hour"],
                start_parts["minute"],
                start_parts["second"],
            )
        else:
            start = datetime.fromtimestamp(Path(rotation["path"]).stat().st_mtime)
    except (OSError, KeyError, ValueError, OverflowError):
        return 0
    elapsed = (datetime.now() - start).total_seconds()
    if elapsed < 0:
        elapsed = 0.0
    position = elapsed % total
    acc = 0.0
    for index, item in enumerate(items):
        segment = item["duration"] + transition
        if position < acc + segment:
            rotation["next_seconds"] = acc + segment - position
            return index
        acc += segment
    return 0


def write_rotation_xml(items: list[dict], transition: float) -> None:
    root = ET.Element("background")
    start_el = ET.SubElement(root, "starttime")
    now = datetime.now()
    for tag, value in [
        ("year", now.year),
        ("month", now.month),
        ("day", now.day),
        ("hour", now.hour),
        ("minute", now.minute),
        ("second", now.second),
    ]:
        ET.SubElement(start_el, tag).text = str(value)

    count = len(items)
    for index, item in enumerate(items):
        static_el = ET.SubElement(root, "static")
        ET.SubElement(static_el, "duration").text = f"{float(item['duration']):.1f}"
        ET.SubElement(static_el, "file").text = item["file"]
        next_file = items[(index + 1) % count]["file"]
        if transition > 0 and next_file != item["file"]:
            trans_el = ET.SubElement(root, "transition", {"type": "overlay"})
            ET.SubElement(trans_el, "duration").text = f"{float(transition):.1f}"
            ET.SubElement(trans_el, "from").text = item["file"]
            ET.SubElement(trans_el, "to").text = next_file

    ET.indent(root, space="  ")
    xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"

    ROTATION_XML.parent.mkdir(parents=True, exist_ok=True)
    if ROTATION_XML.is_file():
        try:
            shutil.copy2(ROTATION_XML, ROTATION_XML.with_name(ROTATION_XML.name + ".bak"))
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{ROTATION_XML.name}.", suffix=".tmp", dir=str(ROTATION_XML.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(xml_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, ROTATION_XML)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def uri_to_path(uri: str | None) -> Path | None:
    if not uri:
        return None
    if uri.startswith("file://"):
        parsed = urlparse(uri)
        try:
            return Path(unquote(parsed.path))
        except (TypeError, ValueError):
            return None
    if uri.startswith("/"):
        return Path(uri)
    return None


def path_key(path: Path) -> str:
    try:
        return str(path.resolve())
    except OSError:
        return os.path.normpath(str(path))


def scan_library() -> dict:
    items: list[dict] = []
    seen: set[str] = set()
    roots = [Path(raw) for raw in read_library_config()["static_folders"]]
    for root in roots:
        if not root.is_dir():
            continue
        root_resolved = root.resolve()
        for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
            dirnames[:] = sorted(name for name in dirnames if not name.startswith("."))
            try:
                depth = len(Path(dirpath).relative_to(root_resolved).parts)
            except ValueError:
                depth = 0
            if depth >= 5:
                dirnames[:] = []
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                file_path = Path(dirpath) / filename
                if file_path.suffix.lower() not in IMAGE_EXTS:
                    continue
                try:
                    stat = file_path.stat()
                except OSError:
                    continue
                # Arquivos vazios (0 byte) não são imagens utilizáveis: ficam fora
                # da biblioteca, mas nunca são apagados nem alterados.
                if stat.st_size <= 0:
                    continue
                key = path_key(file_path)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    folder = str(file_path.parent.relative_to(HOME))
                except ValueError:
                    folder = str(file_path.parent)
                items.append(
                    {
                        "path": key,
                        "name": filename,
                        "folder": folder,
                        "size": stat.st_size,
                        "mtime": int(stat.st_mtime),
                        "version": str(stat.st_mtime_ns),
                    }
                )
    items.sort(key=lambda item: (item["folder"].casefold(), item["name"].casefold()))
    folder_counts: dict[str, int] = {}
    for item in items:
        folder_counts[item["folder"]] = folder_counts.get(item["folder"], 0) + 1
    folders = [
        {"path": folder, "count": count}
        for folder, count in sorted(folder_counts.items(), key=lambda pair: pair[0].casefold())
    ]
    return {"items": items, "folders": folders}


def wallpaper_state() -> dict:
    picture_uri = gsettings_get_string("org.gnome.desktop.background", "picture-uri")
    picture_uri_dark = gsettings_get_string("org.gnome.desktop.background", "picture-uri-dark")
    picture_options = gsettings_get_string("org.gnome.desktop.background", "picture-options") or "zoom"

    rotation = parse_rotation_xml(ROTATION_XML)
    dark = gsettings_get_string("org.gnome.desktop.interface", "color-scheme") == "prefer-dark"
    current_path = uri_to_path(picture_uri_dark if dark and picture_uri_dark else picture_uri)
    current_key = path_key(current_path) if current_path else None
    rotation_key = path_key(ROTATION_XML)
    is_rotation_active = current_key == rotation_key

    default_key = path_key(BLUEFIN_DEFAULT_PATH)
    fixed_key = path_key(BLUEFIN_FIXED_XML)
    is_bluefin_default = False
    if current_path is not None:
        resolved = path_key(current_path)
        is_bluefin_default = (
            resolved == default_key
            or resolved == fixed_key
            or "/usr/share/backgrounds/bluefin/" in resolved
            or resolved.startswith("/var/lib/bluefin/backgrounds/")
        )

    active_index = None
    preview_path = None
    kind = "other"
    if is_rotation_active:
        kind = "rotation"
        active_index = rotation_active_index(rotation)
        if active_index is not None and rotation["items"]:
            candidate = Path(rotation["items"][active_index]["file"])
            if candidate.is_file() and candidate.suffix.lower() in IMAGE_EXTS:
                preview_path = str(candidate)
    elif is_bluefin_default:
        kind = "bluefin-default"
        if current_path.suffix.lower() == ".xml":
            slideshow = parse_rotation_xml(current_path)
            index = rotation_active_index(slideshow)
            if index is not None:
                frame = safe_image_file(slideshow["items"][index]["file"])
                if frame:
                    preview_path = str(frame)
        elif safe_image_file(str(current_path)):
            preview_path = str(current_path)
    elif current_path is not None and current_path.is_file() and current_path.suffix.lower() in IMAGE_EXTS:
        kind = "single"
        preview_path = str(current_path)

    library = scan_library()
    return {
        "current": {
            "picture_uri": picture_uri,
            "picture_uri_dark": picture_uri_dark,
            "picture_options": picture_options,
            "kind": kind,
            "path": current_key,
            "preview_path": preview_path,
            "preview_version": media_version(preview_path),
            "is_rotation_active": is_rotation_active,
            "is_bluefin_default": is_bluefin_default,
        },
        "rotation": {**rotation, "active": is_rotation_active, "active_index": active_index,
                     "login": bool(login_rotation().get("images"))},
        "options": PICTURE_OPTIONS,
        "library": library["items"],
        "folders": library["folders"],
        "storage": {"rotation_xml": str(ROTATION_XML)},
        "bluefin_default": {
            "uri": BLUEFIN_DEFAULT_URI,
            "path": str(BLUEFIN_DEFAULT_PATH),
            "available": BLUEFIN_DEFAULT_PATH.exists(),
        },
    }


# ---------------------------------------------------------------------------
# Feed compatível de temas e ícones
# ---------------------------------------------------------------------------


def installed_packages():
    current = current_theme()
    layer = active_layer_theme()
    result = []
    for group, roots, keys in (
        ("themes", theme_search_dirs(), ("gtk_theme", "shell_theme")),
        ("icons", icon_search_dirs(), ("icon_theme", "cursor_theme")),
    ):
        for base, source in roots:
            try:
                folders = list(base.iterdir())
            except OSError:
                continue
            for folder in folders:
                if not folder.is_dir() or folder.name.startswith(".") or folder.name.casefold() in packages.RESERVED:
                    continue
                labels = []
                if group == "themes":
                    if (folder / "gnome-shell/gnome-shell.css").is_file():
                        labels.append("Shell")
                    if any((folder / version / "gtk.css").is_file() for version in ("gtk-4.0", "gtk-3.0")):
                        labels.append("GTK")
                else:
                    if (folder / "cursors").is_dir():
                        labels.append("Cursores")
                    if (folder / "index.theme").is_file() and not labels:
                        labels.append("Ícones")
                if not labels:
                    continue
                reason = ""
                if source != "Usuário":
                    reason = "Sistema"
                elif base.is_symlink() or folder.is_symlink() or not packages.valid_name(folder.name):
                    reason = "Protegido"
                elif folder.name in [current.get(key) for key in keys] or (layer and folder.resolve() == layer.resolve()):
                    reason = "Em uso"
                result.append(dict(path=str(folder), name=folder.name, kind=" + ".join(labels), reason=reason))
    return sorted(result, key=lambda item: (item["reason"] == "Sistema", item["name"].casefold()))


def remove_package(path):
    item = next((row for row in installed_packages() if row["path"] == path), None)
    if not item or item["reason"] or DRY_RUN:
        raise AppError("Só é possível remover conjuntos do usuário que não estejam em uso.", 409)
    run_cmd(["gio", "trash", "--", path])
    return {"message": f"{item['name']} enviado à lixeira.", "state": build_state()}


def install_package(filename, receive):
    if DRY_RUN or not isinstance(filename, str) or not packages.SUFFIX.search(filename):
        raise AppError("Selecione um pacote ZIP ou TAR válido.")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "package"
        root = Path(tmp) / "contents"
        root.mkdir()
        try:
            receive(archive)
            found = packages.discover(root, filename, packages.unpack(archive, root))
        except ValueError as exc:
            raise AppError(str(exc)) from exc
        except (OSError, RuntimeError, EOFError, tarfile.TarError, zipfile.BadZipFile) as exc:
            raise AppError("Falha ao obter ou extrair o pacote. Verifique a conexão e o formato.") from exc
        with MUTATION_LOCK:
            targets = {}
            for folder, name, group in found:
                themes = group == "themes"
                base = authorial_manager.INSTALL_DIR if themes else Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "icons"
                target = base / name
                roots = theme_search_dirs() if themes else icon_search_dirs()
                if base.is_symlink() or target in targets or any(os.path.lexists(parent / name) for parent, _ in roots):
                    raise AppError(f"Destino protegido ou já instalado: {name}. Nada foi substituído.", 409)
                if themes and (folder / "gnome-shell/gnome-shell.css").is_file():
                    shell_compat = shell_theme_compatibility(folder)
                    if not shell_compat["compatible"]:
                        reason = shell_compat.get("reason") or "incompatível com o GNOME Shell atual."
                        raise AppError(f"{name}: {reason} Nada foi instalado.", 409)
                if themes and (folder / "gtk-4.0").is_dir():
                    gtk_compat = gtk_css_compatibility(folder)
                    if not gtk_compat["compatible"]:
                        raise AppError(
                            f"{name}: {gtk_compat['reason']} O tema não foi instalado.",
                            409,
                        )
                targets[target] = folder
            created = []
            try:
                for target, folder in targets.items():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.mkdir()
                    created.append(target)
                    shutil.copytree(folder, target, symlinks=True, dirs_exist_ok=True)
            except OSError as exc:
                for target in created:
                    shutil.rmtree(target, ignore_errors=True)
                raise AppError("Não foi possível copiar o pacote.") from exc
            names = ", ".join(target.name for target in created)
            return {"message": f"Instalado: {names}. Selecione em Aparência.", "state": build_state()}


def theme_feed_state() -> list[dict]:
    options = scan_themes()
    installed_themes = {
        str(entry["name"]).casefold()
        for key in ("gtk", "gtk_incompatible")
        for entry in options.get(key, [])
    }
    installed_icons = {str(entry["name"]).casefold() for entry in options.get("icons", [])}
    major = shell_version_info().get("major")
    result = []
    for item in THEME_ICON_FEED:
        feed_item = dict(item)
        install_name = str(item.get("install_name") or item["id"]).casefold()
        feed_item["installed"] = install_name in installed_themes or install_name in installed_icons
        feed_item["compatible"] = not major or major in item.get("gnome", [])
        result.append(feed_item)
    return result


def swap_directory(staging: Path, target: Path, backup_name: str | None = None) -> None:
    """Troca `target` por `staging` sem janela em que nada exista.

    O conteúdo anterior é renomeado ao lado do destino e só é apagado depois da
    troca. Com `backup_name`, ele é guardado em STATE_DIR/backups em vez de
    apagado. Em caso de falha, o original volta ao lugar.
    """
    if target.is_symlink() or target.is_file():
        raise OSError(f"{target} não é uma pasta comum.")
    old = None
    if target.exists():
        old = target.with_name(f".{target.name}.vesper-old-{secrets.token_hex(4)}")
        target.rename(old)
    try:
        staging.rename(target)
    except OSError:
        if old is not None:
            old.rename(target)
        raise
    if old is None:
        return
    if backup_name:
        keep = STATE_DIR / "backups" / "dirs" / backup_name
        try:
            keep.parent.mkdir(parents=True, exist_ok=True)
            if keep.exists():
                shutil.rmtree(keep)
            shutil.move(str(old), keep)
            return
        except OSError as exc:
            print(f"Backup de {target} adiado: {exc}", file=sys.stderr)
    shutil.rmtree(old, ignore_errors=True)


def copy_directory_atomically(source: Path, target: Path, backup_name: str | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.vesper-new-", dir=target.parent))
    try:
        staging.rmdir()
        shutil.copytree(source, staging, symlinks=True)
        swap_directory(staging, target, backup_name)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def theme_feed_install(payload: dict) -> dict:
    """Baixa e instala um tema curado, verificando sempre a compatibilidade.

    A verificação acontece duas vezes: antes do download (versão-maior do
    GNOME Shell atual contra a lista suportada) e depois da extração
    (declaração/cobertura do CSS do Shell, quando o tema inclui o Shell).
    Nada é aplicado: apenas os arquivos são instalados em ~/.themes ou ~/.icons.
    """
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    item_id = str(payload.get("id", "")).strip()
    item = next((entry for entry in THEME_ICON_FEED if entry["id"] == item_id), None)
    if item is None:
        raise AppError("Tema curado não encontrado.", 404)

    version = shell_version_info()
    major = version.get("major")
    if major and major not in item.get("gnome", []):
        raise AppError(
            f"“{item['name']}” não é compatível com GNOME {version.get('display') or major}. "
            "A instalação foi cancelada.",
            409,
        )

    if item.get("asset_kind") == "local" or not item.get("repo"):
        raise AppError(
            f"“{item['name']}” já faz parte do projeto; nenhum download é necessário.",
            409,
        )

    # -- resolve a URL do pacote -------------------------------------------
    try:
        if item["asset_kind"] == "release":
            release = github_latest_release(item["repo"])
            asset = next(
                (
                    entry
                    for entry in release.get("assets", [])
                    if str(entry.get("name", "")).startswith(item["asset_prefix"])
                    and str(entry.get("name", "")).endswith((".tar.xz", ".zip"))
                ),
                None,
            )
            if asset is None or not asset.get("browser_download_url"):
                raise AppError(
                    f"O release de “{item['name']}” não traz um pacote instalável.",
                    502,
                )
            archive_url = asset["browser_download_url"]
            archive_name = asset["name"]
            source_tag = release.get("tag_name", "")
        else:  # source zip da última tag
            release = github_latest_release(item["repo"])
            tag = release.get("tag_name", "")
            if not tag:
                raise AppError(f"Não encontrei a última versão de “{item['name']}”.", 502)
            archive_url = f"https://github.com/{item['repo']}/archive/refs/tags/{tag}.zip"
            archive_name = f"{item['id']}-{tag}.zip"
            source_tag = tag
    except urllib.error.URLError as exc:
        raise AppError(f"Não foi possível consultar o GitHub: {exc}", 502)
    except TimeoutError:
        raise AppError("O GitHub demorou demais para responder.", 502)

    # -- baixa e extrai ------------------------------------------------------
    tmp = tempfile.TemporaryDirectory(prefix=f"{APP_ID}-theme-")
    try:
        archive_path = Path(tmp.name) / Path(archive_name).name
        req = urllib.request.Request(archive_url, headers={"User-Agent": APP_ID})
        with urllib.request.urlopen(req, timeout=60) as response, archive_path.open("xb") as target:
            while chunk := response.read(1024 * 1024):
                if target.tell() + len(chunk) > packages.MAX_UPLOAD:
                    raise AppError("O pacote ultrapassa 128 MB.", 413)
                target.write(chunk)
        extract_dir = Path(tmp.name) / "extracted"
        extract_dir.mkdir()
        try:
            # Mesmos limites do catálogo: tamanho, entradas, caminhos e links.
            packages.unpack(archive_path, extract_dir)
        except (ValueError, zipfile.BadZipFile, tarfile.TarError) as exc:
            raise AppError(f"Pacote de “{item['name']}” recusado: {exc}", 502)

        # -- localiza os diretórios de tema/ícone ---------------------------
        install_root = str(item.get("install_root") or "themes")
        found: list[Path] = []
        if install_root == "icons":
            for candidate in extract_dir.rglob("index.theme"):
                theme_dir = candidate.parent
                if theme_dir != extract_dir and theme_dir not in found:
                    found.append(theme_dir)
        else:
            for marker in ("gtk-4.0", "gtk-3.0"):
                for candidate in extract_dir.rglob(marker):
                    theme_dir = candidate.parent
                    if theme_dir != extract_dir and theme_dir not in found:
                        found.append(theme_dir)
        if item.get("source_subdir"):
            # O GitHub nomeia a pasta raiz como "<repo>-<tag sem v>".
            wanted = [path / item["source_subdir"] for path in extract_dir.iterdir()
                      if path.is_dir() and (path / item["source_subdir"]).is_dir()]
            if wanted:
                found = wanted[:1]
        if not found:
            raise AppError(
                f"O pacote de “{item['name']}” não contém um tema/ícone válido.",
                502,
            )

        # -- verificação de compatibilidade pós-extração ---------------------
        # A parte do GNOME Shell só entra se for compatível com a versão atual
        # (declaração ou cobertura do CSS). A camada GTK 4 precisa passar pelo
        # parser do GTK instalado: CSS quebrado pode inutilizar os aplicativos
        # e por isso cancela a instalação em vez de ser copiado. Ícones seguem
        # sem restrição de CSS. Um pacote que fique vazio é recusado.
        dropped_shell: list[str] = []
        skipped_dirs: list[Path] = []
        for theme_dir in found:
            if (theme_dir / "gtk-4.0").is_dir():
                gtk_compat = gtk_css_compatibility(theme_dir)
                if not gtk_compat["compatible"]:
                    raise AppError(
                        f"“{item['name']}” não foi instalado: {gtk_compat['reason']}",
                        409,
                    )
            shell_css = theme_dir / "gnome-shell" / "gnome-shell.css"
            if not shell_css.is_file() or not major:
                continue
            compat = shell_theme_compatibility(theme_dir)
            if compat.get("compatible") or _declares_shell_major(theme_dir, major):
                continue
            dropped_shell.append(
                f"parte do Shell de “{theme_dir.name}” "
                f"({compat.get('coverage') or 0}% de cobertura)"
            )
            shutil.rmtree(theme_dir / "gnome-shell")
            has_gtk = (theme_dir / "gtk-3.0").is_dir() or (theme_dir / "gtk-4.0").is_dir()
            has_icons = (theme_dir / "index.theme").is_file()
            if install_root == "themes" and not has_gtk:
                skipped_dirs.append(theme_dir)
        for theme_dir in skipped_dirs:
            found.remove(theme_dir)
        if not found:
            raise AppError(
                f"Nenhuma parte de “{item['name']}” é compatível com GNOME "
                f"{version.get('display') or major}. A instalação foi cancelada.",
                409,
            )

        # -- instala: troca atômica; a versão anterior vai para os backups ----
        target_root = HOME / (".icons" if install_root == "icons" else ".themes")
        target_root.mkdir(parents=True, exist_ok=True)
        installed_names: list[str] = []
        with MUTATION_LOCK:
            for theme_dir in found:
                if not packages.valid_name(theme_dir.name):
                    raise AppError(f"Nome de tema inválido: {theme_dir.name}.", 502)
                destination = target_root / theme_dir.name
                try:
                    copy_directory_atomically(
                        theme_dir, destination, f"{install_root}-{theme_dir.name}")
                except OSError:
                    raise AppError(f"Falha ao instalar “{theme_dir.name}”.", 500)
                installed_names.append(theme_dir.name)
    finally:
        tmp.cleanup()

    label = ", ".join(installed_names)
    message = (
        f"“{item['name']}” instalado ({label}) em "
        f"{'~/.icons' if install_root == 'icons' else '~/.themes'}. "
        "Nenhum tema foi aplicado; escolha-o na lista de temas acima quando quiser."
    )
    if install_root == "themes" and any(
        gtk4_layer_available(HOME / ".themes" / name) for name in installed_names
    ):
        message += (
            " Este tema inclui a camada GTK 4: ao selecioná-lo em “Tema GTK 3/4”, "
            "os apps modernos (libadwaita) também recebem o visual."
        )
    if dropped_shell:
        message += (
            " Aviso: " + "; ".join(dropped_shell)
            + " não é compatível com a versão atual do GNOME Shell e foi descartada."
        )
    return {"message": message, "state": build_state()}


def github_latest_release(repo: str, timeout: int = 25) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"User-Agent": APP_ID, "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


# ---------------------------------------------------------------------------
# Estado completo
# ---------------------------------------------------------------------------


def authorial_generate(payload: dict) -> dict:
    """Gera e instala um tema autoral Vesper (Shell + camada GTK 4/libadwaita).

    O tema vira um diretório comum em ~/.local/share/themes/<Nome> e entra na
    lista normal de temas; nada é aplicado automaticamente.
    """
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    theme_id = str(payload.get("id", "")).strip()
    try:
        info = authorial_manager.generate_theme(
            theme_id, install_dir=authorial_manager.INSTALL_DIR
        )
    except authorial_manager.AuthorialThemeError as exc:
        raise AppError(str(exc), 400) from exc
    except OSError as exc:
        raise AppError(f"Falha ao gerar o tema autoral: {exc}", 500) from exc
    compat = shell_theme_compatibility(Path(info["path"]))
    if not compat.get("compatible"):
        raise AppError(
            "O tema autoral gerado não passou na verificação de compatibilidade "
            f"com o GNOME Shell: {compat.get('reason')}",
            500,
        )
    return {
        "theme": {**info, "coverage": compat.get("coverage")},
        "message": (
            f"Tema autoral “{info['name']}” gerado e instalado "
            f"({compat.get('coverage')}% dos estilos do GNOME Shell). "
            "Selecione-o na lista de temas para aplicar."
        ),
        "state": build_state(),
    }


def authorial_apply(payload: dict) -> dict:
    """Gera (se preciso) e aplica um tema autoral Vesper: Shell + GTK 4 + estilo."""
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    theme_id = str(payload.get("id", "")).strip()
    entry = next(
        (item for item in authorial_manager.catalog_state() if item["id"] == theme_id),
        None,
    )
    if entry is None:
        raise AppError("Tema autoral não encontrado.", 404)
    name = entry["name"]
    if not entry["installed"]:
        try:
            info = authorial_manager.generate_theme(
                theme_id, install_dir=authorial_manager.INSTALL_DIR
            )
        except authorial_manager.AuthorialThemeError as exc:
            raise AppError(str(exc), 400) from exc
        except OSError as exc:
            raise AppError(f"Falha ao gerar o tema autoral: {exc}", 500) from exc
        name = info["name"]
    result = apply_theme(
        {
            "gtk_theme": name,
            "shell_theme": name,
            "color_scheme": "prefer-dark" if entry["appearance"] == "dark" else "prefer-light",
        }
    )
    result["message"] = (
        f"Tema autoral “{name}” aplicado (Shell + GTK 4/libadwaita, "
        f"{'escuro' if entry['appearance'] == 'dark' else 'claro'})."
    )
    return result


# ---------------------------------------------------------------------------
# Blur my Shell embutido (clone + preset da configuração atual)
# ---------------------------------------------------------------------------


def blurmy_bundled() -> bool:
    return (BLURMY_BUNDLE_DIR / "metadata.json").is_file()


def blurmy_user_installed() -> bool:
    return (BLURMY_DIR / "metadata.json").is_file() and not BLURMY_DIR.is_symlink()


def blurmy_system_installed() -> bool:
    return (BLURMY_SYSTEM_DIR / "metadata.json").is_file()


def blurmy_settings_present() -> bool:
    """Já existe configuração do Blur my Shell no dconf do usuário?"""
    try:
        res = subprocess.run(
            ["dconf", "dump", BLURMY_DCONF_PATH],
            capture_output=True,
            text=True,
            timeout=10,
            env=external_env(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return True  # na dúvida, não sobrescreve nada
    if res.returncode != 0:
        return True
    return bool((res.stdout or "").strip())


def blurmy_apply_preset() -> bool:
    """Carrega o preset embutido (configuração atual) no dconf do usuário."""
    if DRY_RUN or not BLURMY_PRESET.is_file():
        return False
    try:
        res = subprocess.run(
            ["dconf", "load", BLURMY_DCONF_PATH],
            input=BLURMY_PRESET.read_text(encoding="utf-8"),
            capture_output=True,
            text=True,
            timeout=15,
            env=external_env(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return res.returncode == 0


def blurmy_enable() -> bool:
    if DRY_RUN:
        return False
    try:
        return run_cmd(
            ["gnome-extensions", "enable", BLURMY_UUID], check=False, timeout=20
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def blurmy_install_extension(seed_preset: bool = True) -> dict:
    """Instala o clone embutido na pasta de extensões do usuário.

    A cópia do usuário tem prioridade sobre a versão do sistema (mesmo UUID)
    e só é carregada pelo Shell no próximo login. Se ainda não houver
    configuração do Blur my Shell no dconf, aplica o preset capturado.
    """
    info = {"installed": False, "seeded": False}
    if DRY_RUN or not blurmy_bundled():
        return info
    try:
        if BLURMY_DIR.is_symlink() or BLURMY_DIR.is_file():
            BLURMY_DIR.unlink()
        # Uma cópia existente (talvez editada pelo usuário) vai para os backups.
        copy_directory_atomically(BLURMY_BUNDLE_DIR, BLURMY_DIR, f"extension-{BLURMY_UUID}")
        info["installed"] = True
    except OSError:
        return info
    if seed_preset and not blurmy_settings_present():
        info["seeded"] = blurmy_apply_preset()
    return info


def blurmy_ensure_installed() -> None:
    """Instala o clone embutido só quando não há nenhuma cópia da extensão.

    Se a distro já traz o Blur my Shell, a cópia do sistema é respeitada (uma
    cópia do usuário teria prioridade e pararia de receber atualizações); a
    instalação do clone fica disponível como ação explícita na interface.
    """
    if blurmy_bundled() and not blurmy_user_installed() and not blurmy_system_installed():
        blurmy_install_extension(seed_preset=True)


BLUR_AREAS = ("panel", "overview", "dash-to-dock", "popup", "appfolder", "lockscreen")
BLUR_SCHEMA = "org.gnome.shell.extensions.blur-my-shell"


def blurmy_command() -> list[str]:
    for root in (BLURMY_DIR, BLURMY_SYSTEM_DIR):
        if (root / "schemas/gschemas.compiled").is_file():
            return ["gsettings", "--schemadir", str(root / "schemas")]
    return ["gsettings"]


def blurmy_areas() -> dict:
    areas = {}
    res = run_cmd([*blurmy_command(), "list-recursively", BLUR_SCHEMA], check=False)
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[1] == "blur" and parts[2] in ("true", "false"):
                area = parts[0].removeprefix(BLUR_SCHEMA + ".")
                if area in BLUR_AREAS:
                    areas[area] = parts[2] == "true"
        if areas:
            return areas
    for area in BLUR_AREAS:
        result = run_cmd([*blurmy_command(), "get", f"{BLUR_SCHEMA}.{area}", "blur"], check=False)
        if result.returncode == 0 and result.stdout.strip() in ("true", "false"):
            areas[area] = result.stdout.strip() == "true"
    return areas


def blurmy_configure(payload: dict) -> dict:
    if (not isinstance(payload, dict) or len(payload) != 1
            or not isinstance(next(iter(payload.values())), bool)):
        raise AppError("Informe uma opção de desfoque válida.")
    key, value = next(iter(payload.items()))
    if key == "enabled":
        run_cmd(["gnome-extensions", "enable" if value else "disable", BLURMY_UUID])
        # The command returns before Shell finishes loading the extension.
        if not DRY_RUN:
            for _ in range(8):
                active = run_cmd(["gnome-extensions", "list", "--active"], check=False, timeout=3)
                if active.returncode or (BLURMY_UUID in active.stdout.splitlines()) == value:
                    break
                time.sleep(0.15)
    elif key in BLUR_AREAS:
        run_cmd([*blurmy_command(), "set", f"{BLUR_SCHEMA}.{key}", "blur", str(value).lower()])
    else:
        raise AppError("Área de desfoque inválida.")
    state = build_state()
    blur = state["blurmy"]
    actual = blur["enabled"] if key == "enabled" else blur["areas"].get(key)
    if actual != value:
        raise AppError("O GNOME não confirmou a alteração do Blur my Shell.", 409)
    message = "Configuração de desfoque salva."
    if key == "enabled":
        message = "Blur my Shell desativado." if not value else (
            "Blur my Shell ativado." if blur["active"] else
            "Blur my Shell habilitado, mas ainda não está ativo na sessão.")
    return {"message": message, "state": state}


def blurmy_state() -> dict:
    bundled = blurmy_bundled()
    installed = blurmy_user_installed()
    system = blurmy_system_installed()
    enabled = active = False
    areas = {}
    if installed or system:
        try:
            enabled = BLURMY_UUID in shell_enabled_extensions()
            if enabled:
                active = BLURMY_UUID in run_cmd(["gnome-extensions", "list", "--active"],
                                               check=False).stdout.splitlines()
            areas = blurmy_areas()
        except AppError:
            pass
    return {
        "uuid": BLURMY_UUID,
        "bundled": bundled,
        "installed": installed,
        "system_installed": system,
        "enabled": enabled,
        "active": active,
        "areas": areas,
        "needs_relogin": installed and enabled and not active,
        "preset_available": BLURMY_PRESET.is_file(),
        "settings_present": blurmy_settings_present(),
    }


def blurmy_install_action(payload: dict) -> dict:
    """Instala/reativa o clone embutido do Blur my Shell e aplica o preset."""
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    if not blurmy_bundled():
        raise AppError("O clone embutido do Blur my Shell está ausente neste pacote.", 500)
    apply_preset = payload.get("preset", True) is not False
    info = blurmy_install_extension(seed_preset=False)
    if not info["installed"]:
        raise AppError("Não foi possível instalar o clone embutido do Blur my Shell.", 500)
    preset_ok = blurmy_apply_preset() if apply_preset else False
    enabled = blurmy_enable() if payload.get("enable", True) is not False else False
    state = blurmy_state()
    parts = ["Clone do Blur my Shell instalado na pasta do usuário"]
    if preset_ok:
        parts.append("preset da configuração atual aplicado")
    if enabled or state["enabled"]:
        parts.append("extensão ativa")
    parts.append("saia e entre novamente na sessão para o Shell carregar a cópia do usuário")
    return {
        "message": "; ".join(parts) + ".",
        "blurmy": state,
        "preset_applied": bool(preset_ok),
        "state": build_state(),
    }


# ---------------------------------------------------------------------------
# Ajustes do GNOME (funções do GNOME Tweaks assumidas pelo Vesper)
# ---------------------------------------------------------------------------

WM_PREFS_SCHEMA = "org.gnome.desktop.wm.preferences"
INTERFACE_SCHEMA = "org.gnome.desktop.interface"
_TITLEBAR_BUTTONS = ("minimize", "maximize", "close")
FONT_ANTIALIASING_VALUES = ("none", "grayscale", "rgba")
FONT_HINTING_VALUES = ("none", "slight", "medium", "full")
_FONT_FIELDS = {
    "interface": (INTERFACE_SCHEMA, "font-name", "fonte da interface"),
    "document": (INTERFACE_SCHEMA, "document-font-name", "fonte de documentos"),
    "monospace": (INTERFACE_SCHEMA, "monospace-font-name", "fonte monoespaçada"),
    "titlebar": (WM_PREFS_SCHEMA, "titlebar-font", "fonte dos títulos de janela"),
    "antialiasing": (INTERFACE_SCHEMA, "font-antialiasing", "suavização de fontes"),
    "hinting": (INTERFACE_SCHEMA, "font-hinting", "hinting de fontes"),
}


def fonts_state() -> dict:
    """Fontes do sistema e opções de renderização (GNOME Tweaks › Fontes)."""
    return {
        "interface": gsettings_get_string(INTERFACE_SCHEMA, "font-name"),
        "document": gsettings_get_string(INTERFACE_SCHEMA, "document-font-name"),
        "monospace": gsettings_get_string(INTERFACE_SCHEMA, "monospace-font-name"),
        "titlebar": gsettings_get_string(WM_PREFS_SCHEMA, "titlebar-font"),
        "titlebar_uses_system": gsettings_get_bool(WM_PREFS_SCHEMA, "titlebar-uses-system-font"),
        "antialiasing": gsettings_get_string(INTERFACE_SCHEMA, "font-antialiasing") or "grayscale",
        "hinting": gsettings_get_string(INTERFACE_SCHEMA, "font-hinting") or "slight",
    }


def _validate_font_value(value: object) -> str:
    if not isinstance(value, str):
        raise AppError("Fonte inválida.")
    text = " ".join(value.split())
    if not text or len(text) > 100 or any(ord(ch) < 32 for ch in text):
        raise AppError("Fonte inválida.")
    if not re.fullmatch(r"[^;<>]+?\s+\d+(?:\.\d+)?(?:\s+@[A-Za-z0-9_]+=[^\s;<>]+)*", text):
        raise AppError(
            "Informe a fonte no formato “Família tamanho” (ex.: Cantarell 11)."
        )
    return text


def desktop_tweaks_state() -> dict:
    """Ajustes de janela/relógio/escala/fontes que antes ficavam no GNOME Tweaks."""
    layout = gsettings_get_string(WM_PREFS_SCHEMA, "button-layout")
    right = layout.split(":", 1)[1] if ":" in layout else ""
    right_buttons = [item for item in right.split(",") if item]
    raw_scale = gsettings_get_raw(INTERFACE_SCHEMA, "text-scaling-factor")
    try:
        scale = round(float(raw_scale), 2)
    except ValueError:
        scale = 1.0
    if not 0.5 <= scale <= 3.0:
        scale = 1.0
    return {
        "button_layout": layout,
        "buttons": {name: name in right_buttons for name in _TITLEBAR_BUTTONS},
        "text_scaling": scale,
        "clock_show_seconds": gsettings_get_bool(INTERFACE_SCHEMA, "clock-show-seconds"),
        "clock_show_weekday": gsettings_get_bool(INTERFACE_SCHEMA, "clock-show-weekday"),
        "clock_show_date": gsettings_get_bool(INTERFACE_SCHEMA, "clock-show-date"),
        "battery_percentage": gsettings_get_bool(INTERFACE_SCHEMA, "show-battery-percentage"),
        "fonts": fonts_state(),
    }


def apply_desktop_tweaks(payload: dict) -> dict:
    """Valida todos os ajustes e só então grava via gsettings."""
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    changed: list[str] = []
    string_writes: list[tuple[str, str, str]] = []
    variant_writes: list[tuple[str, str, object]] = []

    def mark(label: str) -> None:
        if label not in changed:
            changed.append(label)

    if "buttons" in payload:
        buttons = payload["buttons"]
        if not isinstance(buttons, dict):
            raise AppError("Botões da barra de título inválidos.")
        current = gsettings_get_string(WM_PREFS_SCHEMA, "button-layout")
        left = current.split(":", 1)[0] if ":" in current else current
        ordered = [name for name in _TITLEBAR_BUTTONS if buttons.get(name) is True]
        string_writes.append((WM_PREFS_SCHEMA, "button-layout", f"{left}:{','.join(ordered)}"))
        mark("botões da barra de título")
    if "text_scaling" in payload:
        raw_scale = payload["text_scaling"]
        if isinstance(raw_scale, bool) or not isinstance(raw_scale, (int, float)):
            raise AppError("Escala de texto inválida.")
        scale = round(float(raw_scale), 2)
        if not 0.5 <= scale <= 3.0:
            raise AppError("Escala de texto fora do intervalo (0,5 a 3,0).")
        variant_writes.append((INTERFACE_SCHEMA, "text-scaling-factor", scale))
        mark("escala de texto")
    toggles = (
        ("clock_show_seconds", "clock-show-seconds", "segundos no relógio"),
        ("clock_show_weekday", "clock-show-weekday", "dia da semana no relógio"),
        ("clock_show_date", "clock-show-date", "data no relógio"),
        ("battery_percentage", "show-battery-percentage", "porcentagem da bateria"),
    )
    for field, key, label in toggles:
        if field not in payload:
            continue
        value = payload[field]
        if not isinstance(value, bool):
            raise AppError(f"Valor inválido para {field}.")
        variant_writes.append((INTERFACE_SCHEMA, key, value))
        mark(label)
    if "fonts" in payload:
        fonts = payload["fonts"]
        if not isinstance(fonts, dict):
            raise AppError("Fontes inválidas.")
        for field, (schema, key, label) in _FONT_FIELDS.items():
            if field not in fonts:
                continue
            value = fonts[field]
            if field == "antialiasing":
                if not isinstance(value, str) or value not in FONT_ANTIALIASING_VALUES:
                    raise AppError("Suavização de fontes inválida.")
            elif field == "hinting":
                if not isinstance(value, str) or value not in FONT_HINTING_VALUES:
                    raise AppError("Hinting de fontes inválido.")
            else:
                value = _validate_font_value(value)
            string_writes.append((schema, key, value))
            mark(label)
        if "titlebar_uses_system" in fonts:
            value = fonts["titlebar_uses_system"]
            if not isinstance(value, bool):
                raise AppError("Valor inválido para a fonte dos títulos de janela.")
            variant_writes.append((WM_PREFS_SCHEMA, "titlebar-uses-system-font", value))
            mark("fonte dos títulos de janela")
        # Alterar a fonte dos títulos deve realmente aplicá-la, mesmo que o
        # sistema estivesse configurado para seguir a fonte da interface.
        if "titlebar" in fonts and "titlebar_uses_system" not in fonts:
            variant_writes.append((WM_PREFS_SCHEMA, "titlebar-uses-system-font", False))
            mark("fonte dos títulos de janela")
    if not string_writes and not variant_writes:
        raise AppError("Nenhum ajuste informado.")
    for schema, key, value in string_writes:
        gsettings_set_string(schema, key, value)
    for schema, key, value in variant_writes:
        gsettings_set_variant(schema, key, value)
    return {
        "message": "Ajustes do GNOME atualizados: " + ", ".join(changed) + ".",
        "desktop_tweaks": desktop_tweaks_state(),
        "state": build_state(),
    }

# ---------------------------------------------------------------------------
# Inicialização automática (GNOME Tweaks › Aplicativos de inicialização)
# ---------------------------------------------------------------------------

APPLICATION_DIRS = (
    HOME / ".local/share/applications",
    Path("/usr/local/share/applications"),
    Path("/usr/share/applications"),
    HOME / ".local/share/flatpak/exports/share/applications",
    Path("/var/lib/flatpak/exports/share/applications"),
)


def _autostart_dir() -> Path:
    return CONFIG_HOME / "autostart"


def _parse_desktop_entry(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    in_entry = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in {
            "Type",
            "Name",
            "Comment",
            "Exec",
            "Icon",
            "Hidden",
            "NoDisplay",
            "Terminal",
            "X-GNOME-Autostart-enabled",
        }:
            values.setdefault(key, value.strip())
    return values


def startup_desktop_candidates() -> list[dict]:
    """Aplicativos instalados disponíveis para iniciar com a sessão."""
    seen: set[str] = set()
    entries: list[dict] = []
    for base in APPLICATION_DIRS:
        try:
            if not base.is_dir():
                continue
            files = sorted(base.glob("*.desktop"), key=lambda item: item.name.casefold())
        except OSError:
            continue
        for path in files:
            if path.name in seen:
                continue
            seen.add(path.name)
            data = _parse_desktop_entry(path)
            if not data.get("Exec") or not data.get("Name"):
                continue
            if data.get("Type", "Application") != "Application":
                continue
            if data.get("NoDisplay", "").lower() == "true":
                continue
            if data.get("Hidden", "").lower() == "true":
                continue
            entries.append(
                {
                    "id": path.name,
                    "name": data["Name"],
                    "comment": data.get("Comment", ""),
                    "exec": data["Exec"],
                    "icon": data.get("Icon", ""),
                }
            )
    entries.sort(key=lambda item: item["name"].casefold())
    return entries[:250]


def startup_state() -> dict:
    directory = _autostart_dir()
    try:
        files = (
            sorted(directory.glob("*.desktop"), key=lambda item: item.name.casefold())
            if directory.is_dir()
            else []
        )
    except OSError:
        files = []
    items: list[dict] = []
    for path in files:
        data = _parse_desktop_entry(path)
        if not data.get("Name") and not data.get("Exec"):
            continue
        hidden = data.get("Hidden", "").lower() == "true"
        disabled = data.get("X-GNOME-Autostart-enabled", "").lower() == "false"
        items.append(
            {
                "id": path.name,
                "name": data.get("Name") or path.stem,
                "comment": data.get("Comment", ""),
                "exec": data.get("Exec", ""),
                "icon": data.get("Icon", ""),
                "enabled": not hidden and not disabled,
            }
        )
    return {
        "dir": str(directory),
        "items": items,
        "candidates": startup_desktop_candidates(),
    }


def _validate_startup_id(raw: object) -> str:
    if not isinstance(raw, str):
        raise AppError("Aplicativo inválido.")
    ident = raw.strip()
    if (
        not ident
        or len(ident) > 160
        or Path(ident).name != ident
        or not ident.endswith(".desktop")
        or ident == ".desktop"
        or any(ch in ident for ch in "/\\\n\r\x00")
    ):
        raise AppError("Aplicativo inválido.")
    return ident


def _write_desktop_values(path: Path, updates: dict[str, str]) -> None:
    if DRY_RUN:
        return
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    if not any(line.strip() == "[Desktop Entry]" for line in lines):
        lines = ["[Desktop Entry]", *lines]
    pending = dict(updates)
    result: list[str] = []
    in_entry = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            if in_entry and pending:
                result.extend(f"{key}={value}" for key, value in pending.items())
                pending.clear()
            in_entry = line == "[Desktop Entry]"
            result.append(raw)
            continue
        if in_entry and "=" in raw and not line.startswith("#"):
            key = raw.split("=", 1)[0].strip()
            if key in pending:
                result.append(f"{key}={pending.pop(key)}")
                continue
        result.append(raw)
    if in_entry and pending:
        result.extend(f"{key}={value}" for key, value in pending.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text("\n".join(result) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def startup_apps_add(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    ident = payload.get("id")
    name = payload.get("name")
    command = payload.get("command")
    comment = ""
    icon = ""
    if isinstance(ident, str) and ident.strip():
        ident = _validate_startup_id(ident)
        candidate = next(
            (item for item in startup_desktop_candidates() if item["id"] == ident),
            None,
        )
        if candidate is None:
            raise AppError("Aplicativo não encontrado entre os instalados.", 404)
        name = candidate["name"]
        command = candidate["exec"]
        comment = candidate.get("comment", "")
        icon = candidate.get("icon", "")
    else:
        if not isinstance(name, str) or not name.strip():
            raise AppError("Informe o nome do aplicativo.")
        name = " ".join(name.split())[:120]
        if any(ord(ch) < 32 for ch in name):
            raise AppError("Nome inválido.")
        if not isinstance(command, str):
            raise AppError("Informe o comando do aplicativo.")
        command = command.strip()
        if not command or len(command) > 500 or any(ord(ch) < 32 for ch in command):
            raise AppError("Comando inválido.")
        slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:48] or "app"
        ident = f"vesper-{slug}.desktop"
    target = _autostart_dir() / ident
    if target.exists():
        raise AppError("Este aplicativo já está na lista de inicialização.", 409)
    if not DRY_RUN:
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={name}\n"
            + (f"Comment={comment}\n" if comment else "")
            + f"Exec={command}\n"
            + (f"Icon={icon}\n" if icon else "")
            + "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        directory = _autostart_dir()
        directory.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, target)
    return {
        "message": f"“{name}” adicionado à inicialização automática.",
        "state": build_state(),
        "startup": startup_state(),
    }


def _existing_startup_path(payload: dict) -> Path:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    ident = _validate_startup_id(payload.get("id"))
    path = _autostart_dir() / ident
    if not path.is_file():
        raise AppError("Aplicativo de inicialização não encontrado.", 404)
    return path


def startup_apps_toggle(payload: dict) -> dict:
    path = _existing_startup_path(payload)
    enabled = payload.get("enabled")
    if not isinstance(enabled, bool):
        raise AppError("Valor inválido para ativar/desativar.")
    data = _parse_desktop_entry(path)
    name = data.get("Name") or path.stem
    _write_desktop_values(
        path,
        {
            "X-GNOME-Autostart-enabled": "true" if enabled else "false",
            "Hidden": "false" if enabled else "true",
        },
    )
    return {
        "message": (
            f"“{name}” {'ativado' if enabled else 'desativado'} na inicialização automática."
        ),
        "state": build_state(),
        "startup": startup_state(),
    }


def startup_apps_remove(payload: dict) -> dict:
    path = _existing_startup_path(payload)
    data = _parse_desktop_entry(path)
    name = data.get("Name") or path.stem
    if not DRY_RUN:
        path.unlink(missing_ok=True)
    return {
        "message": f"“{name}” removido da inicialização automática.",
        "state": build_state(),
        "startup": startup_state(),
    }


def build_state() -> dict:
    with gsettings_snapshot():
        return _build_state()


def _build_state() -> dict:
    installed = UNINSTALLER.is_file()
    return {
        "app": {
            "id": APP_ID,
            "title": APP_TITLE,
            "version": VERSION,
            "home": str(HOME),
            "installed": installed,
            "uninstall_command": str(UNINSTALLER),
            "rotation_xml": str(ROTATION_XML),
        },
        "theme": {
            "current": current_theme(),
            "packages": installed_packages(),
            "feed": theme_feed_state(),
            "options": scan_themes(),
            "authorial": authorial_manager.catalog_state(),
            "factory": FACTORY_THEME,
        },
        "wallpaper": wallpaper_state(),
        "library_config": read_library_config(),
        "live_wallpaper": live_wallpaper_state(),
        "blurmy": blurmy_state(),
        "desktop_tweaks": desktop_tweaks_state(),
        "startup": startup_state(),
        "gdm": gdm_state(),
    }


# ---------------------------------------------------------------------------
# Tela de login (GDM)
# ---------------------------------------------------------------------------

GDM_POSTER = HOME / ".local/share/backgrounds/vesper-gdm-poster.jpg"
GDM_SYSTEM_POSTER = Path("/usr/local/share/backgrounds/vesper-gdm-poster.jpg")
GDM_SNIPPET_NAME = "00-vesper-gdm-background"
GDM_DCONF_DIR = Path("/etc/dconf/db/gdm.d")
GDM_INSTALLED_SNIPPET = GDM_DCONF_DIR / GDM_SNIPPET_NAME
GDM_THEME = Path("/usr/share/gnome-shell/gnome-shell-theme.gresource")
GDM_SESSION = Path("/usr/lib/systemd/user/gnome-session@gnome-login.target.d/gnome-login.session.conf")
GDM_DROPIN = Path("/etc/systemd/user/org.gnome.Shell@gdm.service.d/80-vesper.conf")
GDM_OVERLAY = Path("/etc/vesper-gdm")
GDM_UNIT = """[Service]
ExecStartPre=-/bin/sh /etc/vesper-gdm/prepare.sh %t/vesper-gdm
Environment="G_RESOURCE_OVERLAYS=/org/gnome/shell/theme=%t/vesper-gdm"
"""
# Rebuild against the installed Shell on each greeter start, as the greeter user.
GDM_PREPARE = r"""set -eu
out=$1
mkdir -p "$out"
for variant in dark light; do
    file=gnome-shell-$variant.css
    rm -f "$out/$file"
    test -r /etc/vesper-gdm/poster.jpg || continue
    /usr/bin/gresource extract /usr/share/gnome-shell/gnome-shell-theme.gresource "/org/gnome/shell/theme/$file" > "$out/$file.tmp" || continue
    grep -q '#lockDialogGroup' "$out/$file.tmp" || continue
    cat >> "$out/$file.tmp" <<'CSS'

#lockDialogGroup {
  background-image: url("file:///etc/vesper-gdm/poster.jpg");
  background-size: cover;
  background-repeat: no-repeat;
}
CSS
    mv "$out/$file.tmp" "$out/$file"
done
"""


def _gdm_overlay_supported():
    try:
        return (GDM_THEME.is_file() and Path("/usr/bin/gresource").is_file()
                and "Requires=org.gnome.Shell@gdm.service" in GDM_SESSION.read_text().splitlines())
    except OSError:
        return False


def _gdm_install_script():
    # Only JPEG bytes come from the user, via stdin. Never run user-provided code.
    return f"""set -eu
PATH=/usr/bin:/bin
umask 022
cd /
install -d -m 755 {GDM_OVERLAY} {GDM_DROPIN.parent}
tmp=$(mktemp -d {GDM_OVERLAY}/.stage.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/poster.jpg"
test -s "$tmp/poster.jpg"
cat > "$tmp/prepare.sh" <<'PREPARE'
{GDM_PREPARE}PREPARE
cat > "$tmp/unit" <<'UNIT'
{GDM_UNIT}UNIT
chmod 644 "$tmp"/*
mv -fT "$tmp/poster.jpg" {GDM_OVERLAY}/poster.jpg
mv -fT "$tmp/prepare.sh" {GDM_OVERLAY}/prepare.sh
mv -fT "$tmp/unit" {GDM_DROPIN}
"""


def media_version(path):
    try:
        return str(Path(path).stat().st_mtime_ns) if path else ""
    except OSError:
        return ""


def gdm_state() -> dict:
    """Estado da personalização da tela de login.

    O GDM roda fora da sessão do usuário (usuário “gdm”) e não carrega
    extensões: não há como reproduzir vídeo nele. O caminho animado é a
    tela de bloqueio (show-on-lock-screen do Live Core). Para o GDM em si,
    o Vesper prepara um quadro estático do vídeo atual + o snippet dconf.
    """
    snippet_installed = False
    try:
        snippet_installed = (
            GDM_SYSTEM_POSTER.is_file()
            and GDM_INSTALLED_SNIPPET.is_file()
            and GDM_INSTALLED_SNIPPET.read_text(encoding="utf-8")
            == _gdm_snippet_content(GDM_SYSTEM_POSTER.as_uri())
        )
    except OSError:
        pass
    overlay = _gdm_overlay_supported()
    system_image = GDM_OVERLAY / "poster.jpg" if overlay else GDM_SYSTEM_POSTER
    try:
        installed = (GDM_DROPIN.read_text() == GDM_UNIT and
                     (GDM_OVERLAY / "prepare.sh").read_text() == GDM_PREPARE
                     if overlay else snippet_installed)
        installed = installed and filecmp.cmp(GDM_POSTER, system_image, shallow=False)
    except OSError:
        installed = False
    return {
        "overlay": overlay,
        "installed": installed,
        # Fato do sistema, não uma preferência: vídeo no GDM não é suportado.
        "supports_video": False,
        "lock_screen_live": "O papel animado na tela de bloqueio é a alternativa animada (Live Core).",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "poster_path": str(GDM_POSTER),
        "poster_exists": GDM_POSTER.is_file(),
        "poster_url": f"/api/wallpaper/gdm-poster/image?v={media_version(GDM_POSTER)}" if GDM_POSTER.is_file() else "",
        "system_poster_path": str(system_image),
        "snippet_path": str(STATE_DIR / "gdm" / GDM_SNIPPET_NAME),
        "snippet_installed": snippet_installed,
        "requires_admin": True,
    }


def gdm_apply_commands() -> list[str]:
    if _gdm_overlay_supported():
        return [f"sudo /bin/sh -c {shlex.quote(_gdm_install_script())} < {shlex.quote(str(GDM_POSTER))}"]
    return [
        f"sudo install -D -m 644 {shlex.quote(str(GDM_POSTER))} {shlex.quote(str(GDM_SYSTEM_POSTER))}",
        f"sudo install -D -m 644 {shlex.quote(str(STATE_DIR / 'gdm' / GDM_SNIPPET_NAME))} {shlex.quote(str(GDM_INSTALLED_SNIPPET))}",
        "sudo dconf update",
    ]


def _gdm_snippet_content(poster_uri: str) -> str:
    return (
        "# Gerado pelo Vesper — fundo estático da tela de login (GDM).\n"
        "# A tela de login não reproduz vídeo; esta imagem é estática.\n"
        "[org/gnome/desktop/background]\n"
        f"picture-uri='{poster_uri}'\n"
        f"picture-uri-dark='{poster_uri}'\n"
        "picture-options='zoom'\n"
    )


def _gdm_write_snippet(poster_uri: str) -> Path:
    snippet_dir = STATE_DIR / "gdm"
    snippet_dir.mkdir(parents=True, exist_ok=True)
    snippet = snippet_dir / GDM_SNIPPET_NAME
    content = _gdm_snippet_content(poster_uri)
    temporary = snippet.with_name(f".{snippet.name}.{os.getpid()}.tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, snippet)
    return snippet


def gdm_generate_poster(payload: dict) -> dict:
    """Extrai um quadro ou converte uma imagem selecionada da biblioteca."""
    if DRY_RUN:
        raise AppError("Geração indisponível no modo de teste.", 409)
    source: Path | None = None
    is_video = False
    mode = payload.get("source", "auto")
    if mode not in ("auto", "video", "wallpaper", "library"):
        raise AppError("Fonte do GDM inválida.", 400)
    if mode == "library":
        selected = payload.get("path")
        if not isinstance(selected, str):
            raise AppError("Selecione uma imagem da biblioteca.", 400)
        allowed = {item["path"] for item in scan_library()["items"]}
        if selected not in allowed:
            raise AppError("Imagem fora da biblioteca configurada.", 400)
        source = Path(selected)
    if mode in ("auto", "video"):
        live = live_wallpaper_state()
        video_path = (live.get("current") or {}).get("video_path") or ""
        if mode == "auto" and (not live.get("active") or not media_version(video_path)):
            video_path = ""
        candidate = Path(video_path) if video_path else None
        if candidate and candidate.is_file() and candidate.suffix.lower() in VIDEO_EXTS and within_root(candidate, HOME):
            source, is_video = candidate, True
    if source is None and mode in ("auto", "wallpaper"):
        current = wallpaper_state().get("current") or {}
        preview = current.get("preview_path")
        source = safe_image_file(preview)
    if source is None:
        raise AppError(
            "Nenhum vídeo ativo ou imagem de fundo para gerar o quadro do GDM.",
            409,
        )
    if payload.get("expected_path", str(source)) != str(source) or (
        payload.get("version") and payload["version"] != media_version(source)
    ):
        raise AppError("O fundo mudou. Atualize a prévia antes de continuar.", 409)
    GDM_POSTER.parent.mkdir(parents=True, exist_ok=True)
    # O ffmpeg deduz o formato pela extensão: o temporário precisa terminar
    # em .jpg, senão a extração falha silenciosamente.
    temporary = GDM_POSTER.with_name(f".{GDM_POSTER.stem}.{os.getpid()}.jpg")
    try:
        if is_video or source.suffix.lower() == ".jxl":
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise AppError("ffmpeg não encontrado para extrair o quadro do vídeo.", 500)
            command = [
                ffmpeg, "-v", "error", "-threads", "1",
                "-ss", "1" if is_video else "0", "-i", str(source),
                "-frames:v", "1", "-q:v", "3", "-y", str(temporary),
            ]
            res = subprocess.run(command, capture_output=True, timeout=60, check=False, env=external_env())
            if is_video and (res.returncode != 0 or not temporary.is_file() or not temporary.stat().st_size):
                # Vídeos curtos podem não ter quadro em 1 s; usa o início.
                command[command.index("-ss") + 1] = "0"
                res = subprocess.run(command, capture_output=True, timeout=60, check=False, env=external_env())
            if res.returncode != 0 or not temporary.is_file() or temporary.stat().st_size <= 0:
                raise AppError("Não foi possível extrair um quadro do vídeo.", 500)
        else:
            from PIL import Image, ImageOps
            with THUMB_LOCK, Image.open(source) as image:
                image = wallpaper_rgb(ImageOps.exif_transpose(image))
                image.save(temporary, "JPEG", quality=90)
            if not temporary.is_file():
                raise AppError("Não foi possível processar a imagem.", 500)
        os.replace(temporary, GDM_POSTER)
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)
    _gdm_write_snippet(GDM_SYSTEM_POSTER.as_uri())
    return {
        "ok": True,
        "message": (
            "Imagem preparada. Clique em Instalar no GDM ou use a alternativa manual."
        ),
        "source": str(source),
        "is_video": is_video,
        "applied": False,
        "commands": gdm_apply_commands(),
        "state": build_state(),
    }


def gdm_install() -> dict:
    """Solicita autorização via polkit para instalar apenas os arquivos do GDM."""
    if DRY_RUN:
        raise AppError("Instalação indisponível no modo de teste.", 409)
    snippet = STATE_DIR / "gdm" / GDM_SNIPPET_NAME
    if not GDM_POSTER.is_file() or not snippet.is_file():
        raise AppError("Prepare a imagem do GDM antes de instalar.", 409)
    if snippet.read_text(encoding="utf-8") != _gdm_snippet_content(GDM_SYSTEM_POSTER.as_uri()):
        raise AppError("Snippet desatualizado: prepare a imagem novamente.", 409)
    pkexec = shutil.which("pkexec")
    if not pkexec:
        raise AppError("pkexec não encontrado. Use os comandos manuais exibidos na tela.", 409)
    # Os destinos e o script são fixos; os caminhos de origem são argumentos
    # posicionais, nunca interpolados no shell privilegiado.
    script = (
        "set -eu\n"
        "/usr/bin/install -D -m 644 -- \"$1\" \"$2\"\n"
        "/usr/bin/install -D -m 644 -- \"$3\" \"$4\"\n"
        "/usr/bin/dconf update\n"
    )
    overlay = _gdm_overlay_supported()
    try:
        if overlay:
            result = subprocess.run(
                [pkexec, "/bin/sh", "-c", _gdm_install_script()],
                input=GDM_POSTER.read_bytes(), capture_output=True, timeout=180, check=False,
                env=external_env(),
            )
            result.stderr = (result.stderr or b"").decode(errors="replace")
        else:
            result = subprocess.run(
                [pkexec, "/bin/sh", "-c", script, "vesper-gdm",
                 str(GDM_POSTER), str(GDM_SYSTEM_POSTER), str(snippet), str(GDM_INSTALLED_SNIPPET)],
                capture_output=True, text=True, timeout=180, check=False,
                env=external_env(),
            )
    except subprocess.TimeoutExpired as exc:
        raise AppError("Tempo esgotado na autorização do administrador.", 504) from exc
    except OSError as exc:
        raise AppError(f"Não foi possível iniciar a autorização: {exc}", 500) from exc
    if result.returncode != 0:
        raise AppError(
            "Instalação cancelada ou recusada pelo polkit. "
            "Verifique o agente de autenticação ou use os comandos manuais. "
            + (result.stderr or "").strip()[-300:],
            409,
        )
    return {
        "ok": True,
        "message": ("Tema instalado para o GDM. Reinicie o computador quando for conveniente."
                    if overlay else "Imagem e snippet instalados. O tema do GDM pode ignorar essa configuração."),
        "state": build_state(),
    }


# ---------------------------------------------------------------------------
# Ações
# ---------------------------------------------------------------------------


def apply_theme(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    options = scan_themes()
    valid = {
        "gtk_theme": {entry["name"] for entry in options["gtk"]},
        "shell_theme": {entry["name"] for entry in options["shell"]},
        "icon_theme": {entry["name"] for entry in options["icons"]},
        "cursor_theme": {entry["name"] for entry in options["cursors"]},
        "color_scheme": {entry["value"] for entry in options["color_schemes"]},
        "accent_color": {entry["value"] for entry in options["accent_colors"]},
    }
    shell_entries = {entry["name"]: entry for entry in options["shell"]}
    gtk_entries = {entry["name"]: entry for entry in options["gtk"]}

    updates: dict[str, str] = {}
    for field, allowed in valid.items():
        if field not in payload:
            continue
        value = payload[field]
        if not isinstance(value, str):
            raise AppError(f"Valor inválido para {field}.")
        if field == "shell_theme" and value == "":
            updates[field] = value
            continue
        if value not in allowed:
            if field == "gtk_theme" and any(
                entry["name"] == value for entry in options.get("gtk_incompatible", [])
            ):
                entry = next(
                    entry for entry in options["gtk_incompatible"] if entry["name"] == value
                )
                raise AppError(
                    f"O tema GTK “{value}” não foi aplicado: {entry['reason']} "
                    "Escolha Adwaita ou um tema compatível.",
                    409,
                )
            if field == "shell_theme" and any(
                entry["name"] == value for entry in options["shell_incompatible"]
            ):
                raise AppError(
                    f"O tema de Shell “{value}” é incompatível com o GNOME Shell "
                    f"{options['shell_version'] or 'atual'} e não foi aplicado. "
                    "Escolha Padrão (Adwaita) ou um tema compatível.",
                    400,
                )
            raise AppError(f"Opção não instalada ou inválida para {field}: {value}")
        updates[field] = value

    if not updates:
        raise AppError("Nenhuma alteração foi informada.")

    # Sem a extensão User Themes (comum no GNOME OS puro) o schema não existe
    # e gravar o nome do tema do Shell falharia depois de já ter alterado o
    # resto; verificamos antes de tocar em qualquer coisa.
    if updates.get("shell_theme") and not user_theme_schema_available():
        raise AppError(
            "O tema do Shell precisa da extensão “User Themes” "
            f"({SHELL_USER_THEME_UUID}), que não está instalada neste sistema "
            "(isso é comum no GNOME OS). Instale-a pelo app Extensões "
            "(extensions.gnome.org) e tente de novo. Nenhuma alteração foi aplicada.",
            409,
        )

    # Temas completos (Shell + GTK 4/libadwaita, como os autorais Vesper)
    # incluem GTK 3/4 + camada libadwaita: escolher o tema no Shell já aplica
    # o GTK correspondente, se instalado.
    auto_gtk = ""
    shell_value = updates.get("shell_theme", "")
    if shell_value and "gtk_theme" not in updates:
        shell_entry = shell_entries.get(shell_value)
        if shell_entry and shell_entry.get("bundled_gtk"):
            updates["gtk_theme"] = shell_value
            auto_gtk = shell_value

    layer_info = None
    # Restaurar apenas o Shell pelo cartão Adwaita deve preservar o GTK 4,
    # mesmo quando o nome em gsettings difere da camada em uso.
    if "gtk_theme" in updates:
        gtk_entry = gtk_entries.get(updates["gtk_theme"])
        target_layer = None
        if gtk_entry and gtk_entry.get("libadwaita_layer") and gtk_entry.get("path"):
            candidate = Path(gtk_entry["path"])
            if not DRY_RUN and candidate.parent == authorial_manager.INSTALL_DIR:
                authorial_manager.upgrade_gtk3_layer(candidate)
            if gtk4_layer_available(candidate):
                target_layer = candidate
        layer_info = sync_libadwaita_layer(target_layer)

    interface = "org.gnome.desktop.interface"
    order = [
        "color_scheme",
        "accent_color",
        "shell_theme",
        "gtk_theme",
        "icon_theme",
        "cursor_theme",
    ]
    user_theme_failed = False
    for field in order:
        if field not in updates:
            continue
        value = updates[field]
        if field == "shell_theme":
            if value:
                user_theme_failed = not ensure_user_theme_enabled()
                gsettings_set_string("org.gnome.shell.extensions.user-theme", "name", value)
            elif user_theme_schema_available():
                gsettings_set_string("org.gnome.shell.extensions.user-theme", "name", "")
        else:
            key = field.replace("_", "-")
            gsettings_set_string(interface, key, value)

    # Deixa o ublue-gtk3-theme-sync (quando ativo) reagir antes de ler o estado.
    if "color_scheme" in updates or "gtk_theme" in updates:
        time.sleep(0.25)

    message = "Tema aplicado."
    extras: list[str] = []
    if updates.get("shell_theme") and user_theme_failed:
        message = "Tema gravado, mas a extensão User Themes não pôde ser ativada."
        extras.append("Ative “User Themes” no app Extensões para o Shell usar o tema.")
    if auto_gtk:
        extras.append(f"O tema {auto_gtk} também foi aplicado ao GTK 3/4.")
    if layer_info:
        installed_now = layer_info.get("installed_now") or ""
        removed = layer_info.get("removed") or ""
        if installed_now:
            if updates.get("shell_theme") == installed_now:
                extras.append(
                    f"Tema completo: {installed_now} aplicado no Shell, no GTK 3/4 e nos apps "
                    "libadwaita (GTK 4)."
                )
            else:
                extras.append(
                    f"Camada libadwaita de {installed_now} ativada para apps modernos (GTK 4)."
                )
        if removed and removed != installed_now:
            extras.append(
                f"Camada libadwaita de {removed} removida; apps modernos voltam ao padrão."
            )
    if extras:
        message = " ".join([message, *extras])

    return {"ok": True, "message": message, "layer": layer_info, "state": build_state()}


def reset_theme() -> dict:
    result = apply_theme(dict(FACTORY_THEME))
    message = "Tema padrão do Bluefin restaurado."
    layer = result.get("layer") or {}
    if layer.get("removed"):
        message += " A camada libadwaita foi removida e os apps modernos voltaram ao padrão."
    result["message"] = message
    return result


def reset_shell_theme() -> dict:
    """Restaura somente o tema do Shell para o padrão do GNOME (Adwaita).

    Mantém o tema GTK, ícones, cursor, esquema claro/escuro e cor de destaque.
    """
    if not user_theme_schema_available():
        return {
            "message": "O tema do Shell já está no padrão do GNOME (User Themes indisponível).",
            "state": build_state(),
        }
    gsettings_set_string("org.gnome.shell.extensions.user-theme", "name", "")
    time.sleep(0.15)  # deixa o Shell/qualquer sincronizador reagir antes do estado
    return {
        "message": "Tema do Shell restaurado para o padrão do GNOME. GTK, ícones e cursor foram mantidos.",
        "state": build_state(),
    }


def set_background_uris(uri: str, options: str | None = None) -> None:
    schema = "org.gnome.desktop.background"
    gsettings_set_string(schema, "picture-uri", uri)
    gsettings_set_string(schema, "picture-uri-dark", uri)
    if options:
        gsettings_set_string(schema, "picture-options", options)


def validate_picture_options(value: object) -> str:
    if value is None:
        return "zoom"
    if not isinstance(value, str) or value not in PICTURE_OPTIONS:
        raise AppError("Enquadramento de papel de parede inválido.")
    return value


def login_rotation() -> dict:
    try:
        data = json.loads((CONFIG_HOME / APP_ID / "login.json").read_text())
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def configure_login(key, value):
    if DRY_RUN:
        return
    config = login_rotation()
    if not value and key not in config:
        return
    if value:
        config[key] = value
    else:
        config.pop(key, None)
    root = CONFIG_HOME / APP_ID
    desktop = CONFIG_HOME / "autostart/vesper-studio-rotation.desktop"

    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
            f.write(text)
        os.replace(f.name, path)

    if config:
        helper = root / "login.js"
        write(helper, (LIVECORE_BUNDLE_DIR.parent / "login.js").read_text())
        escaped = str(helper).replace("%", "%%")
        for char in ('\\', '"', '`', '$'):
            escaped = escaped.replace(char, '\\' + char)
        escaped = escaped.replace('\\', '\\\\')
        write(desktop, "[Desktop Entry]\nType=Application\nName=Vesper Rotation\n"
              f'Exec=gjs "{escaped}"\nOnlyShowIn=GNOME;\nNoDisplay=true\n')
    else:
        desktop.unlink(missing_ok=True)
    write(root / "login.json", json.dumps(config, ensure_ascii=False))


def show_static_background() -> None:
    # The renderer overlays GNOME's background. Keep its video and preferences
    # for the next activation; only remove the overlay after a successful write.
    if HANABI_UUID in shell_enabled_extensions():
        run_cmd(["gnome-extensions", "disable", HANABI_UUID])


def save_rotation(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise AppError("Adicione ao menos uma imagem à rotação.")
    if len(raw_items) > 200:
        raise AppError("A rotação aceita no máximo 200 imagens.")

    try:
        transition = float(payload.get("transition", 5.0))
    except (TypeError, ValueError) as exc:
        raise AppError("Duração de transição inválida.") from exc
    if not 0 <= transition <= 60:
        raise AppError("A transição deve ficar entre 0 e 60 segundos.")

    try:
        duration = float(payload.get("duration", 1800))
    except (TypeError, ValueError) as exc:
        raise AppError("Duração global da rotação inválida.") from exc
    if not 6 <= duration <= 604800:
        raise AppError("A duração global deve ficar entre 6 segundos e 7 dias.")

    items: list[dict] = []
    seen_files: set[str] = set()
    for entry in raw_items:
        if not isinstance(entry, dict):
            raise AppError("Item de rotação inválido.")
        resolved = safe_image_file(entry.get("file"))
        if resolved is None:
            raise AppError(
                f"Arquivo de imagem ausente, vazio ou não permitido: {entry.get('file')!r}. "
                "Remova o item da lista para continuar."
            )
        file_key = str(resolved)
        if file_key in seen_files:
            raise AppError(f"A imagem já está na rotação: {resolved.name}")
        seen_files.add(file_key)
        items.append({"file": file_key, "duration": round(duration, 3)})

    options = validate_picture_options(payload.get("options"))
    login = payload.get("login", False)
    if not isinstance(login, bool):
        raise AppError("Frequência de rotação inválida.")
    files = [item["file"] for item in items]
    current = uri_to_path(gsettings_get_string("org.gnome.desktop.background", "picture-uri"))
    write_rotation_xml(items, transition)
    if login:
        initial = str(current) if str(current) in files else files[0]
        set_background_uris(Path(initial).as_uri(), options)
    else:
        # Gravar novamente o mesmo URI não emite changed no GSettings.
        if current and path_key(current) == path_key(ROTATION_XML):
            set_background_uris(Path(files[0]).as_uri())
        set_background_uris(ROTATION_XML.resolve().as_uri(), options)
    configure_login("images", files if login else None)
    show_static_background()
    return {
        "ok": True,
        "message": ("A imagem mudará a cada login." if login else
                    f"Rotação salva e ativada com {len(items)} imagem(ns)."),
        "state": build_state(),
    }


def apply_single_wallpaper(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    resolved = safe_image_file(payload.get("path"))
    if resolved is None:
        raise AppError("Imagem inválida, vazia ou indisponível.")
    options = validate_picture_options(payload.get("options"))
    set_background_uris(resolved.as_uri(), options)
    configure_login("images", None)
    show_static_background()
    return {
        "ok": True,
        "message": f"Papel de parede fixo aplicado: {resolved.name}",
        "state": build_state(),
    }


def xml_has_declaration(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            head = handle.read(64)
    except OSError:
        return False
    return head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<?xml")


def bluefin_month_source() -> Path | None:
    """XML do Bluefin para o mês/hemisfério atuais.

    Reproduz a escolha de /usr/libexec/bluefin-dynamic-wallpaper: mês atual no
    hemisfério norte; no sul, estações deslocadas em 6 meses (latitude negativa
    via GeoClue). Sem GeoClue/XML do mês, usa o link current-bluefin.xml.
    """
    base = Path("/usr/share/backgrounds/bluefin")
    source = None
    if base.is_dir():
        month = int(time.strftime("%m"))
        try:
            res = run_cmd(["/usr/libexec/get-geoclue-latitude"], check=False, timeout=6)
            if res.returncode == 0 and (res.stdout or "").strip().startswith("-"):
                month = (month + 5) % 12 + 1
        except Exception:
            pass
        candidate = base / f"{month:02d}-bluefin.xml"
        if candidate.is_file():
            source = candidate
    if source is None and BLUEFIN_DEFAULT_PATH.is_file():
        source = BLUEFIN_DEFAULT_PATH
    return source


def bluefin_default_usable_path() -> Path | None:
    """Caminho de um XML padrão do Bluefin que o GNOME Shell atual consiga abrir.

    Os NN-bluefin.xml da imagem não começam com <?xml ...?>. O GNOME Shell 51
    detecta o arquivo como text/plain e o fundo falha com
    "Gly.LoaderError: Unknown image format: text/plain". Quando isso ocorre,
    gravamos uma cópia com a declaração XML em ~/.local/share/backgrounds/
    (os caminhos internos do XML continuam apontando para /usr/share).
    """
    source = bluefin_month_source()
    if source is None:
        return None
    if xml_has_declaration(source):
        return source
    try:
        data = source.read_bytes()
        fixed = b'<?xml version="1.0" encoding="UTF-8"?>\n' + data
        BLUEFIN_FIXED_XML.parent.mkdir(parents=True, exist_ok=True)
        if not BLUEFIN_FIXED_XML.is_file() or BLUEFIN_FIXED_XML.read_bytes() != fixed:
            BLUEFIN_FIXED_XML.write_bytes(fixed)
    except OSError:
        return source
    return BLUEFIN_FIXED_XML


def restore_bluefin_wallpaper(payload: dict) -> dict:
    options = validate_picture_options(payload.get("options") if isinstance(payload, dict) else None)
    configure_login("images", None)
    usable = bluefin_default_usable_path()
    if usable is not None:
        set_background_uris(usable.as_uri(), options)
        message = "Papel de parede dinâmico padrão do Bluefin restaurado."
        if usable == BLUEFIN_FIXED_XML:
            message += (
                " (O XML original do Bluefin não tem declaração <?xml?> e falha no "
                "GNOME Shell 51; foi usada uma cópia normalizada em ~/.local/share/backgrounds/bluefin-default.xml, "
                "atualizada diariamente pelo serviço bluefin-wallpaper-fixed.)"
            )
    else:
        # GNOME OS sem a camada Bluefin: volta ao papel de parede padrão do GNOME.
        schema = "org.gnome.desktop.background"
        for key in ("picture-uri", "picture-uri-dark", "picture-options"):
            run_cmd(["gsettings", "reset", schema, key])
        message = (
            "O papel padrão do Bluefin não existe neste sistema; "
            "o papel de parede padrão do GNOME foi restaurado."
        )
    show_static_background()
    return {"ok": True, "message": message, "state": build_state()}


def update_picture_options(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    options = payload.get("options")
    if not isinstance(options, str) or options not in PICTURE_OPTIONS:
        raise AppError("Enquadramento de papel de parede inválido.")
    gsettings_set_string("org.gnome.desktop.background", "picture-options", options)
    return {"ok": True, "message": "Enquadramento atualizado.", "state": build_state()}


def uninstall_app() -> dict:
    if not UNINSTALLER.is_file():
        raise AppError("O webapp não está instalado por este script.", 400)
    command = f"sleep 1.0; exec {shlex.quote(str(UNINSTALLER))} --from-app"
    subprocess.Popen(
        ["bash", "-c", command],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
        env=external_env(),
    )
    return {
        "ok": True,
        "message": "Desinstalação iniciada. O webapp será removido e o servidor encerrado.",
    }


# ---------------------------------------------------------------------------
# Papel de parede vivo (extensão Live Core embutida)
# ---------------------------------------------------------------------------


def hanabi_installed() -> bool:
    return (HANABI_DIR / "metadata.json").is_file()


def livecore_install_extension() -> bool:
    """Instala a extensão Live Core embutida no pacote do webapp.

    Copia a pasta do bundle para ~/.local/share/gnome-shell/extensions e
    compila o schema GSettings do usuário. Não habilita a extensão: no GNOME
    Wayland o Shell só carrega extensões novas após relogin.
    """
    if DRY_RUN or not LIVECORE_BUNDLE_DIR.is_dir() or not (LIVECORE_BUNDLE_DIR / "metadata.json").is_file():
        return False
    try:
        if HANABI_DIR.is_symlink():
            return False
        copy_directory_atomically(LIVECORE_BUNDLE_DIR, HANABI_DIR, f"extension-{HANABI_UUID}")
        schema_src = LIVECORE_BUNDLE_DIR / f"{HANABI_SCHEMA}.gschema.xml"
        if schema_src.is_file():
            USER_SCHEMAS_DIR.mkdir(parents=True, exist_ok=True)
            schema_dst = USER_SCHEMAS_DIR / schema_src.name
            shutil.copyfile(schema_src, schema_dst)
            run_cmd(["glib-compile-schemas", str(USER_SCHEMAS_DIR)], check=False, timeout=30)
    except OSError:
        return False
    return True


# Apenas versões distribuídas sem alterações locais, com o mesmo schema.
LIVECORE_PREVIOUS = {
    "4e7830901ab2e548c01c1d1a2db33f56672bb5c7269282b5d57f3ae219979f61",
    "1473cb2acd667ceea131afe18d11bc3a31536881b9a1514ced558d0b23117937",
    "2a5e646972f9a9996ecd12a70cadbe4b1952dac5a0cdeeb3e4082886145757a9",
    "5d45d5947789e66f96a330d4d0672715067ab1e913be5cd868210c69437bbfdc",
    "5326727fb8d427141fb06245d1eac369ac6090138051a6d5a9a258027d08314e",
    "b85d90017e53d917a4eab1e27dc7b1e24d1de6f32f71782da64de56a869e76e8",
    "400b231e27da6ebb8e8deaded868d56f1d767f5e817f9c24c92da7b21485f9c1",  # v0.2.16
}


def livecore_update_script(relative="extension.js") -> bool:
    target = HANABI_DIR / relative
    source = LIVECORE_BUNDLE_DIR / relative
    known = LIVECORE_PREVIOUS if relative == "extension.js" else {
        "e399a6a43ceb73e1b12114106ebbf71ebe05e2ba775a42d15ba011709986ece6",
        "45ed5a0944cef24963450676392831b04a343482cb04678151c938d14de17ef8",
    }
    if target.parent.is_symlink() or not target.is_file():
        return False
    if DRY_RUN or target.is_symlink() or HANABI_DIR.is_symlink() or not source.is_file():
        return False
    try:
        original = target.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        if digest not in known or original == source.read_bytes():
            return False
        backup = STATE_DIR / "backups" / digest / target.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            with backup.open("xb") as stream:
                stream.write(original)
        if backup.read_bytes() != original:
            return False
        with tempfile.TemporaryDirectory(dir=HANABI_DIR) as staging:
            candidate = Path(staging) / "extension.js"
            shutil.copyfile(source, candidate)
            if target.read_bytes() != original:
                return False
            os.replace(candidate, target)
        return True
    except OSError as exc:
        print(f"Live Core: atualização adiada: {exc}", file=sys.stderr)
        return False


def livecore_ensure_installed() -> None:
    """Instala a extensão embutida se ela ainda não estiver no sistema."""
    if hanabi_installed():
        return
    livecore_install_extension()


_LOADED_CACHE: dict[str, object] = {"at": 0.0, "value": False}
_LOADED_CACHE_TTL = 15.0


def extension_info_failed(info: str) -> bool:
    """`gnome-extensions info` retorna 0 mesmo com a extensão em ERROR.

    A linha de estado é traduzida ("State:", "Estado:"...), mas o valor não.
    """
    for line in (info or "").splitlines():
        _, sep, value = line.partition(":")
        if sep and value.strip().upper().replace(" ", "_") in {"ERROR", "OUT_OF_DATE"}:
            return True
    return False


def hanabi_loaded_by_shell(force: bool = False) -> bool:
    """O Shell em execução já carregou a extensão? (Wayland exige relogin.)

    A consulta via `gnome-extensions info` ativa o serviço D-Bus
    org.gnome.Shell.Extensions; com o watchdog e a página consultando o estado
    com frequência, isso virava um processo por poucos segundos. O resultado
    fica em cache por 15 s; ações que precisam de certeza usam force=True.
    """
    # No teste isolado não há Shell nem gnome-extensions. A ausência do
    # componente não deve transformar uma atualização da biblioteca em 500.
    if DRY_RUN:
        return False
    now = time.monotonic()
    if not force and now - float(_LOADED_CACHE["at"]) < _LOADED_CACHE_TTL:
        return bool(_LOADED_CACHE["value"])
    result = run_cmd(["gnome-extensions", "info", HANABI_UUID], check=False)
    value = result.returncode == 0 and not extension_info_failed(result.stdout)
    _LOADED_CACHE["at"] = now
    _LOADED_CACHE["value"] = value
    return value


def _gnome_shell_start_time() -> float | None:
    """Início do processo gnome-shell em execução, em epoch (somente leitura)."""
    try:
        btime = None
        with open("/proc/stat", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("btime "):
                    btime = int(line.split()[1])
                    break
        if btime is None:
            return None
        ticks = os.sysconf("SC_CLK_TCK")
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if (entry / "comm").read_text(encoding="utf-8").strip() != "gnome-shell":
                    continue
                stat = (entry / "stat").read_text(encoding="utf-8")
                start_ticks = int(stat.rsplit(")", 1)[1].split()[19])
                return btime + start_ticks / ticks
            except (OSError, ValueError, IndexError):
                continue
    except (OSError, ValueError):
        return None
    return None


def livecore_script_stale() -> bool:
    """O JS da extensão foi atualizado depois que esta sessão do GNOME iniciou?

    O Shell importa `extension.js` uma vez por sessão; substituir o arquivo em
    disco não troca o módulo em memória. Sem detectar isso, o Vesper mostrava
    "extensão ativa" enquanto a integração antiga (inclusive com o Blur my
    Shell) continuava rodando até o próximo logout/login.
    """
    started = _gnome_shell_start_time()
    if started is None:
        return False
    for relative in ("extension.js", "renderer/renderer.js"):
        try:
            if (HANABI_DIR / relative).stat().st_mtime > started + 1.0:
                return True
        except OSError:
            continue
    return False


def hanabi_schema_available() -> bool:
    return run_cmd(["gsettings", "get", HANABI_SCHEMA, "video-path"], check=False).returncode == 0


def safe_video_file(raw_path: object) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path:
        return None
    try:
        candidate = Path(raw_path)
    except (TypeError, ValueError):
        return None
    if not candidate.is_absolute():
        return None
    try:
        resolved = candidate.resolve(strict=True)
        if not resolved.is_file():
            return None
        if resolved.stat().st_size <= 0 or resolved.suffix.lower() not in VIDEO_EXTS:
            return None
    except (OSError, RuntimeError):
        return None
    for root in ALLOWED_IMAGE_ROOTS:
        try:
            if within_root(resolved, root.resolve()):
                return resolved
        except OSError:
            continue
    return None


def import_wallpaper_folder(payload: dict) -> dict:
    """Importa uma pasta existente dentro de $HOME para a biblioteca do app."""
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    kind = payload.get("kind", "static")
    if kind not in {"static", "live"}:
        raise AppError("Tipo de importação inválido.")
    raw_source = payload.get("folder")
    if not isinstance(raw_source, str) or not raw_source.strip():
        raise AppError("Informe uma pasta para importar.")
    source = Path(raw_source).expanduser()
    if not source.is_absolute():
        raise AppError("A pasta deve ser informada com caminho absoluto.")
    try:
        source = source.resolve(strict=True)
    except (OSError, RuntimeError):
        raise AppError("Pasta não encontrada ou inacessível.")
    if not source.is_dir():
        raise AppError("O caminho informado não é uma pasta.")
    if not within_root(source, HOME):
        raise AppError("Por segurança, importe somente pastas dentro da sua pasta pessoal.")

    allowed = IMAGE_EXTS if kind == "static" else VIDEO_EXTS
    destination = IMPORT_STATIC_DIR if kind == "static" else IMPORT_LIVE_DIR
    destination.mkdir(parents=True, exist_ok=True)

    imported: list[dict] = []
    skipped: list[str] = []
    max_file = 2 * 1024 * 1024 * 1024
    try:
        entries = sorted(source.rglob("*"), key=lambda p: str(p).casefold())
    except OSError as exc:
        raise AppError(f"Não foi possível ler a pasta: {exc}", 500)

    for candidate in entries:
        limit = LIVE_VIDEO_LIMIT if kind == "live" else 1000
        if len(imported) >= limit:
            skipped.append(str(candidate.relative_to(source)))
            continue
        if candidate.is_symlink() or not candidate.is_file():
            continue
        if candidate.suffix.lower() not in allowed:
            continue
        try:
            stat = candidate.stat()
        except OSError:
            continue
        if stat.st_size <= 0 or stat.st_size > max_file:
            skipped.append(str(candidate.relative_to(source)))
            continue
        try:
            if not within_root(candidate.resolve(strict=True), source):
                continue
        except (OSError, RuntimeError):
            continue

        relative = candidate.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target_stat = target.stat()
            if target_stat.st_size == stat.st_size:
                skipped.append(str(relative))
                continue
            stem, suffix = target.stem, target.suffix
            target = target.parent / f"{stem}-{secrets.token_hex(4)}{suffix}"
        try:
            shutil.copy2(candidate, target)
        except (OSError, shutil.Error) as exc:
            skipped.append(f"{relative}: {exc}")
            continue
        imported.append({
            "path": str(target),
            "name": target.name,
            "folder": str(target.parent.relative_to(HOME)),
            "size": target.stat().st_size,
        })

    if not imported:
        raise AppError("Nenhum arquivo compatível foi encontrado na pasta.")
    return {
        "message": f"Importação concluída: {len(imported)} arquivo(s) copiado(s).",
        "imported": imported,
        "skipped": skipped,
        "destination": str(destination),
        "state": build_state(),
    }


def scan_videos() -> list[dict]:
    """Vídeos disponíveis nas pastas configuradas pelo usuário."""
    items: list[dict] = []
    seen: set[str] = set()
    roots = [Path(raw) for raw in read_library_config()["live_folders"]]
    for root in roots:
        if not root.is_dir():
            continue
        root_resolved = root.resolve()
        for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
            dirnames[:] = sorted(name for name in dirnames if not name.startswith("."))
            try:
                depth = len(Path(dirpath).relative_to(root_resolved).parts)
            except ValueError:
                depth = 0
            if depth >= 5:
                dirnames[:] = []
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                file_path = Path(dirpath) / filename
                if file_path.suffix.lower() not in VIDEO_EXTS:
                    continue
                try:
                    stat = file_path.stat()
                except OSError:
                    continue
                if stat.st_size <= 0:
                    continue
                key = path_key(file_path)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    folder = str(file_path.parent.relative_to(HOME))
                except ValueError:
                    folder = str(file_path.parent)
                items.append(
                    {
                        "path": key,
                        "name": filename,
                        "folder": folder,
                        "size": stat.st_size,
                        "mtime": int(stat.st_mtime),
                    }
                )
                if len(items) >= LIVE_VIDEO_LIMIT:
                    break
            if len(items) >= LIVE_VIDEO_LIMIT:
                break
        if len(items) >= LIVE_VIDEO_LIMIT:
            break
    items.sort(key=lambda item: (item["folder"].casefold(), item["name"].casefold()))
    return items


def hanabi_renderer_object_path() -> str:
    return "/" + HANABI_RENDERER_APP_ID.replace(".", "/")


def hanabi_renderer_playing() -> bool | None:
    """Consulta o D-Bus do renderer Hanabi (None se não estiver rodando)."""
    res = run_cmd(
        [
            "gdbus",
            "call",
            "--session",
            "--dest",
            HANABI_RENDERER_APP_ID,
            "--object-path",
            hanabi_renderer_object_path(),
            "--method",
            "org.freedesktop.DBus.Properties.Get",
            HANABI_RENDERER_APP_ID,
            "isPlaying",
        ],
        check=False,
        timeout=3,
    )
    if res.returncode != 0:
        return None
    raw = (res.stdout or "").strip()
    if "true" in raw:
        return True
    if "false" in raw:
        return False
    return None


def hanabi_renderer_call(method: str) -> bool:
    """Chama setPlay/setPause no renderer Hanabi via D-Bus."""
    res = run_cmd(
        [
            "gdbus",
            "call",
            "--session",
            "--dest",
            HANABI_RENDERER_APP_ID,
            "--object-path",
            hanabi_renderer_object_path(),
            "--method",
            f"{HANABI_RENDERER_APP_ID}.{method}",
        ],
        check=False,
        timeout=5,
    )
    return res.returncode == 0


def live_wallpaper_state() -> dict:
    installed = hanabi_installed()
    loaded = hanabi_loaded_by_shell()
    script_stale = installed and loaded and livecore_script_stale()
    available = installed and hanabi_schema_available()
    enabled = installed and loaded and HANABI_UUID in shell_enabled_extensions()
    raw_video_path = gsettings_get_string(HANABI_SCHEMA, "video-path") if available else ""
    video_file = safe_video_file(raw_video_path) if raw_video_path else None
    video_missing = bool(raw_video_path) and video_file is None
    video_path = str(video_file) if video_file is not None else ""
    active = enabled and bool(video_path)
    playing = hanabi_renderer_playing() if active else None
    renderer_pids = hanabi_renderer_pids() if enabled else []
    return {
        "supported": True,
        "extension": {
            "uuid": HANABI_UUID,
            "installed": installed,
            "loaded": loaded,
            "needs_relogin": installed and (not loaded or script_stale),
            "script_stale": script_stale,
            "schema_available": available,
            "enabled": enabled,
            "renderer": HANABI_RENDERER_APP_ID,
            "renderer_processes": len(renderer_pids),
            "renderer_needs_restart": len(renderer_pids) > 1,
        },
        "active": active,
        "playing": playing,
        "paused": bool(active and playing is False),
        "current": {
            "video_path": video_path,
            "video_version": media_version(video_path),
            "video_name": Path(video_path).name if video_path else "",
            "video_missing": video_missing,
            "mute": gsettings_get_bool(HANABI_SCHEMA, "mute") if available else False,
            "volume": gsettings_get_int(HANABI_SCHEMA, "volume") if available else 50,
            "content_fit": gsettings_get_int(HANABI_SCHEMA, "content-fit") if available else 1,
            "pause_on_fullscreen": (
                gsettings_get_int(HANABI_SCHEMA, "pause-on-maximize-or-fullscreen")
                if available
                else 0
            ),
            "show_on_lock_screen": (
                gsettings_get_bool(HANABI_SCHEMA, "show-on-lock-screen")
                if available
                else True
            ),
            "pause_on_focus": gsettings_get_bool(HANABI_SCHEMA, "pause-on-focus") if available else False,
            "pause_on_mpris": gsettings_get_bool(HANABI_SCHEMA, "pause-on-mpris-playing") if available else False,
            "pause_on_battery": gsettings_get_int(HANABI_SCHEMA, "pause-on-battery") if available else 0,
            "random_start": gsettings_get_bool(HANABI_SCHEMA, "random-start-position") if available else False,
            "change_wallpaper": (gsettings_get_bool(HANABI_SCHEMA, "change-wallpaper") or bool(login_rotation().get("videos"))) if available else False,
            "change_wallpaper_login": bool(login_rotation().get("videos")),
            "change_wallpaper_directory": gsettings_get_string(HANABI_SCHEMA, "change-wallpaper-directory-path") if available else "",
            "change_wallpaper_interval": gsettings_get_int(HANABI_SCHEMA, "change-wallpaper-interval") if available else 15,
            "change_wallpaper_mode": gsettings_get_int(HANABI_SCHEMA, "change-wallpaper-mode") if available else 1,
            "corner_radius": gsettings_get_int(HANABI_SCHEMA, "corner-radius") if available else 30,
        },
        "options": {
            "videos": scan_videos(),
            "content_fits": [
                {"value": 0, "label": "Preencher (fill)"},
                {"value": 1, "label": "Conter (sem distorção)"},
                {"value": 2, "label": "Cobrir (recorta as bordas)"},
                {"value": 3, "label": "Reduzir quando maior"},
            ],
            "pause_modes": [
                {"value": 0, "label": "Nunca pausar"},
                {"value": 1, "label": "Pausar em tela cheia"},
                {"value": 2, "label": "Pausar em tela cheia ou maximizado"},
            ],
        },
    }


def hanabi_renderer_pids() -> list[int]:
    """Lista somente os processos reais do renderer Live Core instalados para o usuário."""
    renderer = str(HANABI_DIR / "renderer" / "renderer.js")
    pids: list[int] = []
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return pids
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except (OSError, PermissionError):
            continue
        args = [os.fsdecode(part) for part in raw.split(b"\0") if part]
        if len(args) < 3 or Path(args[0]).name != "gjs":
            continue
        if renderer in args:
            pids.append(int(entry.name))
    return sorted(pids)


def hanabi_wait_for_renderer(timeout: float = 8.0) -> bool:
    """Aguarda uma única instância do renderer responder no D-Bus."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if len(hanabi_renderer_pids()) == 1 and hanabi_renderer_playing() is True:
            return True
        time.sleep(0.25)
    return False


def hanabi_renderer_health(*, enabled_extensions=None) -> dict:
    """Retorna uma leitura leve para detectar processos presos ou reinícios em ciclo."""
    installed = hanabi_installed()
    loaded = hanabi_loaded_by_shell()
    script_stale = installed and loaded and livecore_script_stale()
    available = installed and hanabi_schema_available()
    enabled = installed and loaded and HANABI_UUID in (
        enabled_extensions if enabled_extensions is not None else shell_enabled_extensions()
    )
    raw_video_path = gsettings_get_string(HANABI_SCHEMA, "video-path") if available else ""
    # Caminho apagado/renomeado não pode manter o watchdog reiniciando um
    # renderer que sempre falha ao abrir o arquivo.
    video_file = safe_video_file(raw_video_path) if raw_video_path else None
    video_path = str(video_file) if video_file is not None else ""
    active = enabled and bool(video_path)
    pids = hanabi_renderer_pids() if enabled else []
    if not installed:
        status = "not_installed"
    elif not available:
        status = "schema_unavailable"
    elif not loaded:
        status = "needs_relogin"
    elif script_stale:
        status = "needs_relogin"
    elif not active:
        status = "inactive"
    elif len(pids) != 1:
        status = "renderer_unavailable"
    else:
        status = "running"
    return {
        "status": status,
        "installed": installed,
        "loaded": loaded,
        "script_stale": script_stale,
        "schema_available": available,
        "needs_relogin": installed and (not loaded or script_stale),
        "active": active,
        "playing": hanabi_renderer_playing() if active else None,
        "renderer_processes": len(pids),
        "renderer_needs_restart": len(pids) > 1,
        "renderer_signature": ",".join(str(pid) for pid in pids),
        "video_missing": bool(raw_video_path) and not video_path,
    }


WATCHDOG_INTERVAL = 5.0
WATCHDOG_IDLE_INTERVAL = 30.0
WATCHDOG_BAD_LIMIT = 2
WATCHDOG_COOLDOWN = 30.0
# Depois de retomar da suspensão, a extensão reinicia o renderer sozinha em
# PrepareForSleep. O watchdog espera esta janela antes de verificar/agir.
WATCHDOG_RESUME_GRACE = 12.0


def _suspend_gap() -> float:
    """Segundos em que o sistema ficou suspenso (BOOTTIME - MONOTONIC)."""
    try:
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)
    except (AttributeError, OSError):
        return 0.0


def greeter_or_screen_saver_active() -> bool:
    result = run_cmd([
        "gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver",
        "--object-path", "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.GetActive",
    ], check=False, timeout=3)
    # Se o estado da tela for desconhecido, evite religar o vídeo por engano.
    return result.returncode != 0 or "false" not in result.stdout


def live_watchdog_loop(stop_event: threading.Event) -> None:
    """Vigia o renderer do papel de parede vivo mesmo sem página aberta.

    Depois de suspender/retomar, a extensão Live Core reinicia o renderer em
    PrepareForSleep. O watchdog não pode reiniciar em paralelo: isso causava
    vários disable/enable da extensão e 3 renderers por retomada. Por isso ele
    observa uma janela de carência (WATCHDOG_RESUME_GRACE) e só age se, depois
    dela, o renderer continuar sendo o mesmo processo de antes da suspensão
    (relógio do GStreamer possivelmente defasado), houver processos duplicados
    ou nenhum renderer com a extensão ativa. Vídeo pausado pelo usuário não é
    reiniciado.
    """
    bad_checks = 0
    last_repair = 0.0
    last_gap = _suspend_gap()
    last_signature = ""
    resume_grace_until = 0.0
    resume_signature = ""
    interval = WATCHDOG_INTERVAL
    while not stop_event.wait(interval):
        interval = WATCHDOG_IDLE_INTERVAL
        try:
            extensions = shell_enabled_extensions() if hanabi_installed() else []
            if HANABI_UUID not in extensions:
                bad_checks = 0
                last_signature = ""
                continue
            health = hanabi_renderer_health(enabled_extensions=extensions)
        except Exception:
            continue
        now = time.monotonic()
        gap = _suspend_gap()
        resumed = gap > last_gap + 2.0
        last_gap = gap
        if not health.get("active"):
            bad_checks = 0
            last_signature = ""
            continue
        interval = WATCHDOG_INTERVAL
        processes = int(health.get("renderer_processes") or 0)
        playing = health.get("playing")
        signature = str(health.get("renderer_signature") or "")
        if resumed:
            # A extensão acabou de receber PrepareForSleep(resume). Não
            # competir com ela: só observa durante a carência.
            resume_grace_until = now + WATCHDOG_RESUME_GRACE
            resume_signature = last_signature
            bad_checks = 0
        if now < resume_grace_until:
            # Registra o novo renderer se ele já subiu; se continuar o mesmo,
            # a verificação ocorre quando a carência terminar.
            if processes == 1 and playing is True:
                last_signature = signature
            continue

        if processes == 0:
            try:
                if greeter_or_screen_saver_active():
                    interval = WATCHDOG_IDLE_INTERVAL
                    bad_checks = 0
                    continue
            except Exception:
                continue

        # Fim da carência de retomada: o processo ainda é o mesmo de antes da
        # suspensão (a extensão não conseguiu renová-lo)?
        resumed_stale = False
        if resume_grace_until:
            if (
                resume_signature
                and processes == 1
                and playing is not False
                and signature == resume_signature
            ):
                resumed_stale = True
            resume_grace_until = 0.0
            resume_signature = ""

        # A extensão pode estar aguardando o backoff de um decoder com falha.
        problematic = processes != 1 or resumed_stale
        if not problematic:
            bad_checks = 0
            if processes == 1 and playing is not False:
                last_signature = signature
            continue
        bad_checks += 1
        limit = 14 if processes == 0 else WATCHDOG_BAD_LIMIT
        if not resumed_stale and bad_checks < limit:
            continue
        if now - last_repair < WATCHDOG_COOLDOWN:
            continue
        # Nunca concorre com uma ação do usuário: se houver uma em andamento,
        # tenta de novo no próximo ciclo. Dentro do lock, confirma que o vídeo
        # continua ativo (o usuário pode tê-lo desligado nesse meio-tempo).
        if not MUTATION_LOCK.acquire(blocking=False):
            continue
        last_repair = now
        bad_checks = 0
        try:
            if HANABI_UUID not in shell_enabled_extensions():
                continue
            recovered = hanabi_restart_renderer(force=True)
            if recovered:
                last_signature = ""
            print(
                f"[watchdog] renderer reiniciado (processos={processes}, retomada_obsoleta={resumed_stale}, recuperado={recovered})",
                flush=True,
            )
        except Exception as exc:
            print(f"[watchdog] falha ao recuperar renderer: {exc}", flush=True)
        finally:
            MUTATION_LOCK.release()


def hanabi_restart_renderer(force: bool = False) -> bool:
    """Recria o renderer quando existem instâncias duplicadas ou um processo preso."""
    if DRY_RUN:
        return False
    if not force and len(hanabi_renderer_pids()) < 2:
        return False
    try:
        run_cmd(["gnome-extensions", "disable", HANABI_UUID], check=False, timeout=10)
        time.sleep(0.3)
        for pid in hanabi_renderer_pids():
            try:
                os.kill(pid, 9)
            except (ProcessLookupError, PermissionError):
                pass
        time.sleep(0.3)
        run_cmd(["gnome-extensions", "enable", HANABI_UUID], check=False, timeout=10)
    except Exception:
        return False
    return hanabi_wait_for_renderer()


def apply_live_wallpaper(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise AppError("Dados inválidos.")
    action = payload.get("action", "apply")
    if action not in {"apply", "stop", "settings", "pause", "resume", "restore", "repair", "battery_saver"}:
        raise AppError("Ação inválida para o papel de parede vivo.")
    if not hanabi_installed():
        raise AppError(
            "A extensão Live Core não está instalada. Reinstale o webapp para restaurá-la "
            "(ela acompanha o pacote) e tente de novo.",
            400,
        )
    if not hanabi_schema_available():
        raise AppError(
            "Os ajustes da extensão Live Core não estão disponíveis. Rode: "
            "glib-compile-schemas ~/.local/share/glib-2.0/schemas",
            500,
        )
    if action in {"apply", "stop", "repair"} and not hanabi_loaded_by_shell(force=True):
        raise AppError(
            "O GNOME Shell (Wayland) só carrega extensões novas depois de sair da "
            "sessão e entrar de novo. Faça logout/login e volte aqui para usar o vídeo.",
            409,
        )
    if action in {"apply", "repair", "pause", "resume"} and livecore_script_stale():
        raise AppError(
            "O Live Core foi atualizado, mas esta sessão do GNOME ainda está usando a "
            "versão anterior. Saia da sessão e entre novamente para aplicar a "
            "integração com o Blur my Shell.",
            409,
        )

    if action == "repair":
        if HANABI_UUID not in shell_enabled_extensions():
            raise AppError("Ative o papel de parede vivo antes de recuperar a renderização.", 409)
        force_repair = payload.get("force") is True
        if len(hanabi_renderer_pids()) == 1 and not force_repair:
            message = "A renderização do papel de parede vivo já está saudável."
        elif not hanabi_restart_renderer(force=True):
            raise AppError(
                "Não foi possível recuperar a renderização do papel de parede vivo.",
                500,
            )
        else:
            message = "Renderização do papel de parede vivo recuperada."
        return {"message": message, "state": build_state()}

    if action == "apply":
        video = safe_video_file(payload.get("video_path"))
        if video is None:
            raise AppError(
                "Escolha um arquivo de vídeo válido (mp4, webm, mkv, m4v ou gif) "
                "que já exista na sua pasta de imagens."
            )
        livecore_ensure_installed()
        previous_video = gsettings_get_string(HANABI_SCHEMA, "video-path")
        was_enabled = HANABI_UUID in shell_enabled_extensions()
        gsettings_set_string(HANABI_SCHEMA, "video-path", str(video))
        if not was_enabled:
            run_cmd(["gnome-extensions", "enable", HANABI_UUID])
        if UPSTREAM_HANABI_UUID in shell_enabled_extensions():
            run_cmd(["gnome-extensions", "disable", UPSTREAM_HANABI_UUID], check=False)
        # A extensão pode já estar habilitada com o renderer morto ou preso:
        # espera o renderer ficar de pé e, se não ficar, recria uma vez.
        if not hanabi_wait_for_renderer(timeout=6.0):
            if not hanabi_restart_renderer(force=True):
                # Não deixa o sistema pela metade: volta ao estado anterior.
                if previous_video:
                    gsettings_set_string(HANABI_SCHEMA, "video-path", previous_video)
                if not was_enabled:
                    run_cmd(["gnome-extensions", "disable", HANABI_UUID], check=False)
                raise AppError(
                    "O GNOME não confirmou a reprodução do vídeo após a recuperação. "
                    "A ativação foi desfeita. Verifique os logs do renderer "
                    "no journal do usuário e os plugins GStreamer do sistema.",
                    503,
                )
        message = (
            f"Papel de parede vivo ativado com {video.name}. Use Pausar para congelar "
            "o vídeo ou Desativar para voltar ao papel de parede comum."
        )
    elif action == "stop":
        show_static_background()
        message = (
            "Papel de parede vivo desativado. O papel de parede comum voltou a aparecer."
        )
    elif action in {"pause", "resume"}:
        enabled = HANABI_UUID in shell_enabled_extensions()
        video = gsettings_get_string(HANABI_SCHEMA, "video-path")
        if not enabled or not video:
            raise AppError("Ative o papel de parede vivo antes de pausar ou retomar.", 409)
        method = "setPause" if action == "pause" else "setPlay"
        if not hanabi_renderer_call(method):
            raise AppError("O renderizador do papel de parede vivo não está em execução.", 409)
        message = "Vídeo pausado." if action == "pause" else "Vídeo retomado."
    elif action == "restore":
        configure_login("videos", None)
        for key, value in HANABI_RENDER_DEFAULTS.items():
            gsettings_set_variant(HANABI_SCHEMA, key, value)
        message = (
            "Renderização do papel de parede vivo restaurada ao padrão "
            "(Conter sem distorção, cantos 30, rotação automática desligada)."
        )
    elif action == "battery_saver":
        # Modo economia em ociosidade: o vídeo só é reproduzido quando alguém
        # pode estar olhando — área de trabalho visível, máquina na tomada e
        # tela acesa. Cobertura de janela, tela de bloqueio, tela apagada
        # (0.1.12) e bateria param a decodificação.
        for key, value in {
            "pause-on-battery": 1,
            "pause-on-maximize-or-fullscreen": 1,
            "pause-on-focus": True,
            "show-on-lock-screen": False,
        }.items():
            gsettings_set_variant(HANABI_SCHEMA, key, value)
        message = (
            "Modo economia aplicado: pausa na bateria, com janelas "
            "maximizadas/em tela cheia e com qualquer janela em foco; "
            "também na tela de bloqueio. Use Restaurar para voltar ao padrão."
        )
    else:
        updates: dict[str, object] = {}
        if "mute" in payload:
            if not isinstance(payload["mute"], bool):
                raise AppError("Valor inválido para 'mute'.")
            updates["mute"] = payload["mute"]
        if "volume" in payload:
            volume = payload["volume"]
            if not isinstance(volume, int) or isinstance(volume, bool) or not 0 <= volume <= 100:
                raise AppError("O volume deve ser um número inteiro entre 0 e 100.")
            updates["volume"] = volume
        if "content_fit" in payload:
            fit = payload["content_fit"]
            if not isinstance(fit, int) or isinstance(fit, bool) or fit not in {0, 1, 2, 3}:
                raise AppError("Enquadramento inválido.")
            updates["content-fit"] = fit
        if "pause_on_fullscreen" in payload:
            mode = payload["pause_on_fullscreen"]
            if not isinstance(mode, int) or isinstance(mode, bool) or mode not in {0, 1, 2}:
                raise AppError("Modo de pausa automática inválido.")
            updates["pause-on-maximize-or-fullscreen"] = mode
        if "show_on_lock_screen" in payload:
            show_lock = payload["show_on_lock_screen"]
            if not isinstance(show_lock, bool):
                raise AppError("Valor inválido para 'show_on_lock_screen'.")
            updates["show-on-lock-screen"] = show_lock
        bool_keys = {
            "pause_on_focus": "pause-on-focus",
            "pause_on_mpris": "pause-on-mpris-playing",
            "random_start": "random-start-position",
            "change_wallpaper": "change-wallpaper",
        }
        for field, key in bool_keys.items():
            if field in payload:
                if not isinstance(payload[field], bool):
                    raise AppError(f"Valor inválido para '{field}'.")
                updates[key] = payload[field]
        if "pause_on_battery" in payload:
            value = payload["pause_on_battery"]
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 2:
                raise AppError("Modo de pausa na bateria deve ficar entre 0 e 2.")
            updates["pause-on-battery"] = value
        if "change_wallpaper_interval" in payload:
            value = payload["change_wallpaper_interval"]
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 1440:
                raise AppError("Intervalo da rotação deve ficar entre 1 e 1440 minutos.")
            updates["change-wallpaper-interval"] = value
        if "change_wallpaper_mode" in payload:
            value = payload["change_wallpaper_mode"]
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 2:
                raise AppError("Modo de rotação deve ficar entre 0 e 2.")
            updates["change-wallpaper-mode"] = value
        if "change_wallpaper_directory" in payload:
            raw = payload["change_wallpaper_directory"]
            if not isinstance(raw, str):
                raise AppError("Pasta da rotação interna inválida.")
            if not raw.strip():
                rotation_enabled = updates.get(
                    "change-wallpaper",
                    gsettings_get_bool(HANABI_SCHEMA, "change-wallpaper"),
                )
                if rotation_enabled:
                    raise AppError("Escolha uma pasta para ativar a rotação automática.")
                updates["change-wallpaper-directory-path"] = ""
            else:
                path = Path(raw).expanduser()
                if path.is_absolute():
                    try:
                        path = path.resolve(strict=True)
                    except (OSError, RuntimeError):
                        raise AppError("Pasta da rotação interna não encontrada.")
                else:
                    raise AppError("Informe o caminho absoluto da pasta da rotação interna.")
                if not path.is_dir() or not within_root(path, HOME):
                    raise AppError("A pasta da rotação interna deve existir dentro da pasta pessoal.")
                updates["change-wallpaper-directory-path"] = str(path)
        if updates.get("change-wallpaper") is True and "change-wallpaper-directory-path" not in updates:
            directory = gsettings_get_string(HANABI_SCHEMA, "change-wallpaper-directory-path")
            candidate = Path(directory).expanduser() if directory else None
            if candidate is None or not candidate.is_dir() or not within_root(candidate.resolve(), HOME):
                raise AppError("Escolha uma pasta válida para ativar a rotação automática.")
        if "corner_radius" in payload:
            value = payload["corner_radius"]
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
                raise AppError("Raio de canto deve ficar entre 0 e 100 pixels.")
            updates["corner-radius"] = value
        if not updates:
            raise AppError("Nenhum ajuste foi informado.")
        if "change-wallpaper" in updates:
            login = payload.get("change_wallpaper_login", False)
            if not isinstance(login, bool):
                raise AppError("Frequência de rotação inválida.")
            login = login and updates["change-wallpaper"]
            configure_login("videos", login)
            # Configure pasta, intervalo e ordem antes de ativar o timer.
            updates["change-wallpaper"] = updates.pop("change-wallpaper") and not login
        for key, value in updates.items():
            gsettings_set_variant(HANABI_SCHEMA, key, value)
        message = "Ajustes do papel de parede vivo salvos."
    return {"message": message, "state": build_state()}


# ---------------------------------------------------------------------------
# Miniaturas
# ---------------------------------------------------------------------------


def wallpaper_rgb(image):
    from PIL import Image
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (13, 23, 42))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def build_thumbnail(source: Path) -> Path | None:
    if source.suffix.lower() == ".jxl":
        return build_video_thumbnail(source)
    try:
        stat = source.stat()
    except OSError:
        return None
    key = hashlib.sha256(
        f"{path_key(source)}|{stat.st_mtime_ns}|{stat.st_size}|v2-jpeg".encode("utf-8", "surrogateescape")
    ).hexdigest()[:32]
    target = THUMB_CACHE / f"{key}.jpg"
    if target.is_file():
        return target
    try:
        from PIL import Image, ImageFile, ImageOps
    except Exception:
        return None
    try:
        THUMB_CACHE.mkdir(parents=True, exist_ok=True)
        with THUMB_LOCK:
            if target.is_file():
                return target
            # Alguns arquivos da biblioteca estão truncados (ex.: 1 MiB exatos).
            # Decodifica o que for possível em vez de deixar o cartão sem miniatura.
            previous_truncated = ImageFile.LOAD_TRUNCATED_IMAGES
            ImageFile.LOAD_TRUNCATED_IMAGES = True
            try:
                with Image.open(source) as image:
                    image = ImageOps.exif_transpose(image)
                    image.thumbnail((520, 360), Image.Resampling.LANCZOS)
                    thumb_image = wallpaper_rgb(image)
                    temporary = THUMB_CACHE / f".{key}.{os.getpid()}.{threading.get_ident()}.tmp"
                    try:
                        thumb_image.save(temporary, "JPEG", quality=82, optimize=True, progressive=True)
                        os.replace(temporary, target)
                    finally:
                        if temporary.exists():
                            try:
                                temporary.unlink()
                            except OSError:
                                pass
            finally:
                ImageFile.LOAD_TRUNCATED_IMAGES = previous_truncated
        return target
    except Exception:
        return None


def build_video_thumbnail(source: Path) -> Path | None:
    """Gera (com ffmpeg) e cacheia um quadro do vídeo para a biblioteca."""
    with VIDEO_THUMB_LOCK:
        return _extract_video_thumbnail(source)


def _extract_video_thumbnail(source: Path) -> Path | None:
    try:
        stat = source.stat()
    except OSError:
        return None
    key = hashlib.sha256(
        f"{path_key(source)}|{stat.st_mtime_ns}|{stat.st_size}|v1-video-jpeg".encode(
            "utf-8", "surrogateescape"
        )
    ).hexdigest()[:32]
    target = THUMB_CACHE / f"v-{key}.jpg"
    if target.is_file():
        return target
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    try:
        THUMB_CACHE.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    temporary = THUMB_CACHE / f".v-{key}.{os.getpid()}.{threading.get_ident()}.jpg"
    command = [
        ffmpeg,
        "-v",
        "error",
        "-threads",
        "1",
        "-filter_threads", "1",
        "-ss",
        "0" if source.suffix.lower() == ".jxl" else "1",
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-vf",
        "scale=520:360:force_original_aspect_ratio=decrease",
        "-q:v",
        "5",
        "-y",
        str(temporary),
    ]
    try:
        res = subprocess.run(command, capture_output=True, timeout=25, check=False, env=external_env())
        if (res.returncode != 0 or not temporary.is_file() or temporary.stat().st_size <= 0):
            # Vídeos muito curtos podem não ter quadro em 1s: tenta o início.
            command[command.index("-ss") + 1] = "0"
            res = subprocess.run(command, capture_output=True, timeout=25, check=False, env=external_env())
        if res.returncode != 0 or not temporary.is_file() or temporary.stat().st_size <= 0:
            return None
        os.replace(temporary, target)
        return target
    except Exception:
        return None
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def json_bytes(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class StudioHandler(BaseHTTPRequestHandler):
    server_version = f"{APP_ID}/{VERSION}"
    protocol_version = "HTTP/1.1"
    # Conexões ociosas ou lentas não prendem uma thread para sempre.
    timeout = 60

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        sys.stderr.write("%s - %s\n" % (self.log_date_time_string(), fmt % args))

    # -- utilitários ------------------------------------------------------

    def _host_allowed(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            hostname = host[1:].split("]", 1)[0]
        else:
            hostname = host.split(":", 1)[0]
        return hostname in {"127.0.0.1", "localhost", "::1"}

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlparse(origin)
        if parsed.scheme != "http":
            return False
        if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            return False
        try:
            port = parsed.port or 80
        except ValueError:
            return False
        return port == self.server.server_port

    def _check_common(self) -> bool:
        if not self._host_allowed():
            self._send_json({"ok": False, "error": "Host não permitido."}, 403)
            return False
        if (self.headers.get("Sec-Fetch-Site") or "").lower() == "cross-site":
            self._send_json({"ok": False, "error": "Origem não permitida."}, 403)
            return False
        return True

    def _check_post(self) -> bool:
        if not self._check_common():
            return False
        if not self._origin_allowed():
            self._send_json({"ok": False, "error": "Origem não permitida."}, 403)
            return False
        if not secrets.compare_digest(self.headers.get("X-CSRF-Token", ""), CSRF_TOKEN):
            self._send_json({"ok": False, "error": "Token de segurança inválido. Recarregue a página."}, 403)
            return False
        return True

    def _send_bytes(
        self,
        body: bytes,
        status: int = 200,
        content_type: str = "application/octet-stream",
        cache_control: str = "no-store",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        # Nada deste servidor pode ser embutido por páginas de outra origem
        # (as miniaturas mostram arquivos da pasta pessoal).
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if status >= 400:
            # Em erros o corpo da requisição pode não ter sido lido.
            self.close_connection = True
            self.send_header("Connection", "close")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, data: object, status: int = 200) -> None:
        if status >= 400 and isinstance(data, dict) and "error" in data:
            # Record the reason, not request bodies, CSRF tokens or query strings.
            self.log_message(
                "API error %s: %s %s: %s",
                status, self.command, urlparse(self.path).path,
                json.dumps(str(data["error"]), ensure_ascii=False),
            )
        self._send_bytes(json_bytes(data), status, "application/json; charset=utf-8")

    def _send_file(self, path: Path, content_type: str | None = None, cache_control: str = "no-cache") -> None:
        try:
            data = path.read_bytes()
        except OSError:
            self._send_json({"ok": False, "error": "Arquivo não encontrado."}, 404)
            return
        if content_type is None:
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in {"application/javascript", "application/json", "image/svg+xml"}:
                content_type += "; charset=utf-8"
        self._send_bytes(data, 200, content_type, cache_control)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError as exc:
            raise AppError("Content-Length inválido.") from exc
        if length > 1024 * 1024:
            raise AppError("Requisição muito grande.", 413)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AppError("JSON inválido.") from exc
        if not isinstance(data, dict):
            raise AppError("JSON deve ser um objeto.")
        return data

    def _query_path(self) -> str | None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        values = query.get("path")
        return values[0] if values else None

    # -- GET --------------------------------------------------------------

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        if not self._check_common():
            return
        parsed = urlparse(self.path)
        route = parsed.path
        try:
            if route == "/api/catalog":
                query = parse_qs(parsed.query)
                try:
                    result = packages.catalog(query.get("kind", ["icons"])[0], int(query.get("page", ["0"])[0]),
                                              query.get("search", [""])[0].strip())
                except (ValueError, OSError, TypeError, KeyError) as exc:
                    raise AppError("Consulta ao GNOME-Look indisponível. Tente novamente.", 502) from exc
                self._send_json({"ok": True, **result})
                return
            if route in {"/", "/index.html"}:
                index_path = STATIC_DIR / "index.html"
                try:
                    html = index_path.read_text(encoding="utf-8")
                except OSError:
                    self._send_json({"ok": False, "error": "Interface não encontrada."}, 500)
                    return
                html = html.replace("__CSRF_TOKEN__", CSRF_TOKEN)
                self._send_bytes(
                    html.encode("utf-8"),
                    200,
                    "text/html; charset=utf-8",
                    "no-store",
                    {"X-Frame-Options": "DENY"},
                )
                return
            if route == "/api/health":
                self._send_json({"ok": True, "app": APP_ID, "title": APP_TITLE, "version": VERSION})
                return
            if route == "/api/state":
                self._send_json({"ok": True, "state": build_state()})
                return
            if route == "/api/theme/sample":
                query = parse_qs(parsed.query)
                sample = theme_sample(query.get("kind", [""])[0], query.get("name", [""])[0],
                                      query.get("slot", ["main"])[0])
                if sample:
                    self._send_bytes(sample[0], 200, sample[1], "private, max-age=300",
                                     {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})
                else:
                    self._send_bytes(b"", 204)
                return
            if route == "/api/authorial-themes/preview":
                theme_id = (parse_qs(parsed.query).get("id") or [""])[0]
                try:
                    svg = authorial_manager.preview_for(theme_id)
                except authorial_manager.AuthorialThemeError:
                    self._send_json({"ok": False, "error": "Tema autoral não encontrado."}, 404)
                    return
                self._send_bytes(
                    svg.encode("utf-8"),
                    200,
                    "image/svg+xml; charset=utf-8",
                    "private, max-age=300",
                )
                return
            if route == "/api/rotation-status":
                rotation = parse_rotation_xml(ROTATION_XML)
                index = rotation_active_index(rotation)
                image = rotation["items"][index]["file"] if index is not None else None
                video = gsettings_get_string(HANABI_SCHEMA, "video-path") if hanabi_installed() else ""
                self._send_json({"ok": True, "index": index, "next": rotation.get("next_seconds"),
                                 "image": image, "image_version": media_version(image),
                                 "video": video, "video_version": media_version(video)})
                return
            if route == "/api/live-health":
                self._send_json({"ok": True, **hanabi_renderer_health()})
                return
            if route == "/api/wallpaper/gdm-poster/image":
                if GDM_POSTER.is_file():
                    self._send_file(GDM_POSTER, "image/jpeg", "no-cache")
                else:
                    self._send_json({"ok": False, "error": "Quadro do GDM ainda não foi gerado."}, 404)
                return
            if route == "/api/image":
                resolved = safe_image_file(self._query_path())
                if resolved is None:
                    self._send_json({"ok": False, "error": "Imagem inválida ou não encontrada."}, 404)
                    return
                content_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
                self._send_file(resolved, content_type, "private, max-age=300")
                return
            if route == "/api/thumb":
                resolved = safe_image_file(self._query_path())
                if resolved is None:
                    self._send_json({"ok": False, "error": "Imagem inválida ou não encontrada."}, 404)
                    return
                thumb = build_thumbnail(resolved)
                if thumb is None:
                    self._send_json({"ok": False, "error": "Miniatura indisponível para este formato."}, 415)
                    return
                self._send_file(thumb, "image/jpeg", "private, max-age=604800, immutable")
                return
            if route == "/api/video-thumb":
                resolved = safe_video_file(self._query_path())
                if resolved is None:
                    self._send_json({"ok": False, "error": "Vídeo inválido ou não encontrado."}, 404)
                    return
                thumb = build_video_thumbnail(resolved)
                if thumb is None:
                    self._send_json({"ok": False, "error": "Miniatura indisponível para este vídeo."}, 415)
                    return
                self._send_file(thumb, "image/jpeg", "private, max-age=604800, immutable")
                return
            if route == "/manifest.webmanifest":
                self._send_file(STATIC_DIR / "manifest.webmanifest", "application/manifest+json; charset=utf-8", "no-cache")
                return
            if route == "/sw.js":
                self._send_file(STATIC_DIR / "sw.js", "application/javascript; charset=utf-8", "no-cache")
                return
            if route == "/favicon.ico" or route == "/favicon.svg":
                self._send_file(STATIC_DIR / "icon.svg", "image/svg+xml; charset=utf-8", "no-cache")
                return
            if route.startswith("/static/"):
                rel = unquote(route[len("/static/") :])
                target = (STATIC_DIR / rel).resolve()
                static_root = STATIC_DIR.resolve()
                if not within_root(target, static_root) or not target.is_file():
                    self._send_json({"ok": False, "error": "Arquivo não encontrado."}, 404)
                    return
                self._send_file(target, None, "no-cache")
                return
            if route.startswith("/api/"):
                self._send_json({"ok": False, "error": "Rota não encontrada."}, 404)
                return
            self._send_bytes(b"Not found\n", 404, "text/plain; charset=utf-8")
        except AppError as exc:
            self._send_json({"ok": False, "error": str(exc)}, exc.status)
        except Exception:
            traceback.print_exc()
            self._send_json({"ok": False, "error": "Erro interno do servidor."}, 500)

    # -- POST -------------------------------------------------------------

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_post():
            return
        parsed = urlparse(self.path)
        route = parsed.path
        try:
            if route == "/api/catalog/import":
                size = self.headers.get("Content-Length", "")
                if not size.isdecimal() or not 0 < int(size) <= packages.MAX_UPLOAD:
                    raise AppError("Selecione um pacote de até 128 MB.", 413)
                def receive(path):
                    remaining = int(size)
                    with path.open("xb") as out:
                        while remaining:
                            chunk = self.rfile.read(min(remaining, 1024 * 1024))
                            if not chunk:
                                raise AppError("Envio interrompido.")
                            out.write(chunk)
                            remaining -= len(chunk)
                result = install_package(parse_qs(parsed.query).get("name", [""])[0], receive)
                self._send_json({"ok": True, **result})
                return
            payload = self._read_json()
            if route == "/api/catalog/install":
                name = payload.get("filename")
                result = install_package(name, lambda path: packages.download(payload.get("id"), name, path))
                self._send_json({"ok": True, **result})
                return
            if route == "/api/theme-feed/install":
                # O download roda fora do lock global; a troca final o adquire.
                self._send_json({"ok": True, **theme_feed_install(payload)})
                return
            with MUTATION_LOCK:
                if route == "/api/catalog/remove":
                    result = remove_package(payload.get("path"))
                elif route == "/api/theme":
                    result = apply_theme(payload)
                elif route == "/api/theme/reset":
                    result = reset_theme()
                elif route == "/api/theme/reset-shell":
                    result = reset_shell_theme()
                elif route == "/api/wallpaper/rotation":
                    result = save_rotation(payload)
                elif route == "/api/wallpaper/single":
                    result = apply_single_wallpaper(payload)
                elif route == "/api/wallpaper/bluefin-default":
                    result = restore_bluefin_wallpaper(payload)
                elif route == "/api/wallpaper/options":
                    result = update_picture_options(payload)
                elif route == "/api/wallpaper/library-config":
                    result = save_library_config(payload)
                elif route == "/api/wallpaper/browse-folders":
                    raw = payload.get("path", "")
                    result = browse_home_dirs(raw)
                elif route == "/api/wallpaper/gdm-poster":
                    result = gdm_generate_poster(payload)
                elif route == "/api/wallpaper/gdm-install":
                    if payload.get("poster_url") != gdm_state()["poster_url"]:
                        raise AppError("Quadro alterado. Prepare a imagem novamente.", 409)
                    result = gdm_install()
                elif route == "/api/wallpaper/import-folder":
                    result = import_wallpaper_folder(payload)
                elif route == "/api/live-wallpaper":
                    result = apply_live_wallpaper(payload)
                elif route == "/api/authorial-themes/generate":
                    result = authorial_generate(payload)
                elif route == "/api/authorial-themes/apply":
                    result = authorial_apply(payload)
                elif route == "/api/blurmy/install":
                    result = blurmy_install_action(payload)
                elif route == "/api/blurmy/settings":
                    result = blurmy_configure(payload)
                elif route == "/api/desktop-tweaks":
                    result = apply_desktop_tweaks(payload)
                elif route == "/api/startup-apps/add":
                    result = startup_apps_add(payload)
                elif route == "/api/startup-apps/toggle":
                    result = startup_apps_toggle(payload)
                elif route == "/api/startup-apps/remove":
                    result = startup_apps_remove(payload)
                elif route == "/api/app/uninstall":
                    result = uninstall_app()
                else:
                    self._send_json({"ok": False, "error": "Rota não encontrada."}, 404)
                    return
            self._send_json({"ok": True, **result})
        except AppError as exc:
            self._send_json({"ok": False, "error": str(exc)}, exc.status)
        except Exception:
            traceback.print_exc()
            self._send_json({"ok": False, "error": "Erro interno do servidor."}, 500)


def main() -> int:
    parser = argparse.ArgumentParser(description="Vesper Studio local server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print("O servidor só pode escutar em endereço local (127.0.0.1).", file=sys.stderr)
        return 2
    if not STATIC_DIR.is_dir():
        print(f"Diretório estático ausente: {STATIC_DIR}", file=sys.stderr)
        return 2

    if not DRY_RUN:
        active = active_layer_theme()
        if active and active.parent == authorial_manager.INSTALL_DIR:
            try:
                authorial_manager.upgrade_gtk3_layer(active)
            except OSError as exc:
                print(f"GTK 3: atualização adiada: {exc}", file=sys.stderr)

    # Garante que a extensão Live Core embutida esteja instalada no usuário.
    if not hanabi_installed():
        livecore_install_extension()
    else:
        changed = livecore_update_script()
        renderer_changed = livecore_update_script("renderer/renderer.js")
        if changed or renderer_changed:
            # Shell caches imported JS modules until the next session.
            print("Live Core atualizado. Saia e entre novamente na sessão do GNOME.", flush=True)

    # Garante o clone embutido do Blur my Shell (com preset da configuração atual).
    blurmy_ensure_installed()

    # Atualiza o auxiliar de rotação por login (Exec com espera para o escopo
    # do systemd do GNOME) sem alterar as preferências salvas.
    existing_login = login_rotation()
    for key in list(existing_login):
        configure_login(key, existing_login.get(key))

    watchdog_stop = threading.Event()
    threading.Thread(
        target=live_watchdog_loop, args=(watchdog_stop,), daemon=True, name="live-watchdog"
    ).start()

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((args.host, args.port), StudioHandler)
    server.daemon_threads = True
    actual_host, actual_port = server.server_address[0], server.server_address[1]
    print(f"Vesper (Live Studio) {VERSION} em http://{actual_host}:{actual_port}", flush=True)
    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
