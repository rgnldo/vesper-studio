#!/usr/bin/env bash
# Vesper Studio (Vesper) — instalador para o usuário atual.
# Não usa sudo, não instala pacotes e não altera temas ou wallpapers.
#
# Modo local: instala a partir dos arquivos deste projeto.
# Modo download (--download): baixa o pacote do webapp e instala — útil quando
# este script é levado sozinho para outra máquina.

set -euo pipefail

APP_ID="vesper-studio"
APP_NAME="Vesper"
SRC_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP_SRC="$SRC_DIR/app"
BIN_SRC="$SRC_DIR/bin"

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
APP_DIR="$DATA_HOME/$APP_ID"
BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/$APP_ID"
UNINSTALLER="$BIN_DIR/$APP_ID-uninstall"
APPLICATIONS_DIR="$DATA_HOME/applications"
ICONS_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
DESKTOP_FILE="$APPLICATIONS_DIR/$APP_ID.desktop"
ICON_FILE="$ICONS_DIR/$APP_ID.svg"
STATE_DIR="$STATE_HOME/$APP_ID"

usage() {
  cat <<'EOF'
Uso: ./install.sh [OPÇÃO]

Sem opções, instala a partir dos arquivos deste projeto, para o usuário atual:
  • aplicativo em ~/.local/share/vesper-studio
  • comandos em ~/.local/bin/vesper-studio e vesper-studio-uninstall
  • atalho no menu de aplicativos e ícone em ~/.local/share/icons
  • servidor local em 127.0.0.1, iniciado sob demanda

Opções:
  --download [FONTE]  Baixa o pacote do webapp e instala (para outra máquina).
                      FONTE pode ser: URL http(s) de um .tar.gz, caminho de um
                      tarball local ou pasta do projeto. Sem FONTE, usa a
                      variável VESPER_STUDIO_DOWNLOAD_URL ou o último release
                      do GitHub (--repo / VESPER_STUDIO_REPO).
  --repo DONO/REPO    Repositório GitHub com releases do projeto (para --download).
  --sha256 HASH       Exige que o pacote baixado tenha este hash SHA-256.
  -h, --help          Mostra esta ajuda.

Exemplos em outra máquina:
  ./install.sh --download https://exemplo.org/vesper-studio-v1.2.0.tar.gz
  ./install.sh --download ~/Downloads/vesper-studio-v1.2.0.tar.gz
  ./install.sh --download --repo dono/vesper-studio
  ./install.sh --download --sha256 <hash> https://exemplo.org/pacote.tar.gz

Ao final, abra pelo menu "Vesper" ou execute: vesper-studio
Para remover: vesper-studio-uninstall
EOF
}

die() {
  echo "Erro: $*" >&2
  exit 1
}

# ---------------------------------------------------------------------------
# Download do pacote (modo --download)
# ---------------------------------------------------------------------------

sha256_of() {
  local file="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$file" | awk '{print $1}'
  else
    python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$file"
  fi
}

fetch_url() {
  local url="$1" out="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fSL --retry 3 --connect-timeout 15 --max-time 300 -o "$out" "$url"
  else
    python3 - "$url" "$out" <<'PY'
import sys, urllib.request
url, out = sys.argv[1], sys.argv[2]
with urllib.request.urlopen(url, timeout=300) as response, open(out, "wb") as target:
    while True:
        chunk = response.read(65536)
        if not chunk:
            break
        target.write(chunk)
PY
  fi
}

fetch_checksum_sidecar() {
  # Best-effort: baixa <url>.sha256 se existir. Falha silenciosa é aceitável.
  local url="$1" out="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --connect-timeout 10 --max-time 30 -o "$out" "${url}.sha256" 2>/dev/null && return 0
  else
    python3 - "${url}.sha256" "$out" <<'PY' >/dev/null 2>&1 && return 0
import sys, urllib.request
url, out = sys.argv[1], sys.argv[2]
with urllib.request.urlopen(url, timeout=30) as response, open(out, "wb") as target:
    target.write(response.read())
PY
  fi
  return 1
}

latest_github_tarball_url() {
  local repo="$1"
  python3 - "$repo" <<'PY'
import json, sys, urllib.request
repo = sys.argv[1]
req = urllib.request.Request(
    f"https://api.github.com/repos/{repo}/releases/latest",
    headers={
        "User-Agent": "vesper-studio-installer",
        "Accept": "application/vnd.github+json",
    },
)
try:
    with urllib.request.urlopen(req, timeout=20) as response:
        data = json.load(response)
except Exception:
    sys.exit(1)
for asset in data.get("assets", []):
    if str(asset.get("name", "")).endswith(".tar.gz"):
        print(asset["browser_download_url"])
        break
PY
}

download_and_install() {
  local source="${DOWNLOAD_SOURCE:-}"

  if [[ -z "$source" && -n "$REPO" ]]; then
    echo "Buscando o último release de github.com/$REPO ..."
    source="$(latest_github_tarball_url "$REPO")" || die "não foi possível encontrar um release com .tar.gz em $REPO"
    echo "  Encontrado: $source"
  fi
  [[ -n "$source" ]] || die "fonte do download não informada.
Use: ./install.sh --download <url|tarball|pasta-do-projeto>
  ou: ./install.sh --download --repo dono/vesper-studio
  ou: export VESPER_STUDIO_DOWNLOAD_URL=<url> && ./install.sh --download"

  # Pasta do projeto já extraída: instala direto dela.
  if [[ -d "$source" ]]; then
    [[ -f "$source/install.sh" && -f "$source/app/server.py" ]] || die "a pasta informada não parece ser o projeto: $source"
    echo "Instalando a partir da pasta: $source"
    bash "$source/install.sh"
    return $?
  fi

  local tmp pkg root rc
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/vesper-studio-download.XXXXXX")"
  pkg="$tmp/pkg.tar.gz"
  rc=0

  if [[ -f "$source" ]]; then
    echo "Usando pacote local: $source"
    cp -- "$source" "$pkg"
  elif [[ "$source" =~ ^https?:// ]]; then
    echo "Baixando: $source"
    fetch_url "$source" "$pkg" || { rm -rf -- "$tmp"; die "falha ao baixar $source"; }
    if [[ -z "$WANT_SHA256" ]]; then
      if fetch_checksum_sidecar "$source" "$tmp/pkg.sha256"; then
        local expected actual
        expected="$(awk '{print $1}' "$tmp/pkg.sha256")"
        actual="$(sha256_of "$pkg")"
        [[ "$actual" == "$expected" ]] || { rm -rf -- "$tmp"; die "o checksum SHA-256 do pacote baixado não confere."; }
        echo "Checksum SHA-256 verificado."
      else
        echo "Aviso: checksum não disponível em ${source}.sha256; prosseguindo sem verificação." >&2
      fi
    fi
  else
    rm -rf -- "$tmp"
    die "fonte do download não encontrada: $source"
  fi

  if [[ -n "$WANT_SHA256" ]]; then
    local actual
    actual="$(sha256_of "$pkg")"
    [[ "$actual" == "$WANT_SHA256" ]] || { rm -rf -- "$tmp"; die "o hash SHA-256 do pacote não confere."; }
    echo "Checksum SHA-256 verificado."
  fi

  echo "Extraindo o pacote..."
  mkdir -p "$tmp/extract"
  tar -xzf "$pkg" -C "$tmp/extract" || { rm -rf -- "$tmp"; die "falha ao extrair (esperado um .tar.gz)."; }
  shopt -s nullglob
  local entries=("$tmp/extract"/*)
  if (( ${#entries[@]} == 1 )) && [[ -d "${entries[0]}" ]]; then
    root="${entries[0]}"
  else
    root="$tmp/extract"
  fi
  [[ -f "$root/app/server.py" && -f "$root/install.sh" ]] || { rm -rf -- "$tmp"; die "o pacote não contém o webapp (app/server.py)."; }

  bash "$root/install.sh" || rc=$?
  rm -rf -- "$tmp"
  if (( rc == 0 )); then
    echo
    echo "Os arquivos temporários do download foram removidos. O webapp instalado fica em"
    echo "~/.local/share/vesper-studio (comando: vesper-studio)."
  fi
  return "$rc"
}

# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------

MODE="local"
DOWNLOAD_SOURCE="${VESPER_STUDIO_DOWNLOAD_URL:-}"
REPO="${VESPER_STUDIO_REPO:-}"
WANT_SHA256=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --download)
      MODE="download"
      shift
      if [[ $# -gt 0 && "$1" != -* ]]; then
        DOWNLOAD_SOURCE="$1"
        shift
      fi
      ;;
    --repo)
      [[ $# -ge 2 ]] || die "--repo requer DONO/REPO (ex.: dono/vesper-studio)"
      REPO="$2"
      MODE="download"
      shift 2
      ;;
    --sha256)
      [[ $# -ge 2 ]] || die "--sha256 requer o hash SHA-256 do pacote"
      WANT_SHA256="$2"
      shift 2
      ;;
    *)
      # Em modo download, aceita a FONTE como argumento solto em qualquer posição
      # (ex.: --download --sha256 HASH <url>).
      if [[ "$MODE" == "download" && -z "$DOWNLOAD_SOURCE" && "$1" != -* ]]; then
        DOWNLOAD_SOURCE="$1"
        shift
      else
        echo "Opção desconhecida: $1 (use --help para ajuda)." >&2
        exit 2
      fi
      ;;
  esac
done

if [[ "$MODE" == "download" ]]; then
  command -v python3 >/dev/null 2>&1 || die "Python 3 é necessário para executar o servidor local do webapp."
  command -v tar >/dev/null 2>&1 || die "tar é necessário para extrair o pacote."
  download_and_install
  exit $?
fi

# ---------------------------------------------------------------------------
# Instalação local (a partir dos arquivos ao lado deste script)
# ---------------------------------------------------------------------------

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 é necessário para executar o servidor local do webapp." >&2
  exit 1
fi

missing=0
for required in \
  "$APP_SRC/server.py" \
  "$APP_SRC/tweaks.py" \
  "$APP_SRC/static/index.html" \
  "$APP_SRC/static/app.js" \
  "$APP_SRC/static/style.css" \
  "$APP_SRC/static/icon.svg" \
  "$APP_SRC/static/icons/icon-192.png" \
  "$APP_SRC/static/icons/icon-512.png" \
  "$APP_SRC/live-core/live-core@vesper-studio/metadata.json" \
  "$APP_SRC/live-core/live-core@vesper-studio/extension.js" \
  "$APP_SRC/live-core/live-core@vesper-studio/renderer/renderer.js" \
  "$APP_SRC/live-core/live-core@vesper-studio/io.github.rgnldo.vesper.live-core.gschema.xml" \
  "$BIN_SRC/vesper-studio" \
  "$BIN_SRC/vesper-studio-uninstall"
do
  if [[ ! -f "$required" ]]; then
    echo "Arquivo ausente no projeto: $required" >&2
    missing=1
  fi
done

if (( missing )); then
  cat >&2 <<'EOF'

Parece que este instalador foi copiado sem os arquivos do webapp (outra máquina?).
Para baixar e instalar o webapp, use uma das opções:

  ./install.sh --download <url-do-tarball>
  ./install.sh --download ~/Downloads/vesper-studio-v1.2.0.tar.gz
  VESPER_STUDIO_REPO=dono/vesper-studio ./install.sh --download

O pacote distribuível é gerado com ./release.sh no projeto. Detalhes: --help.
EOF
  exit 1
fi

echo "Instalando $APP_NAME para o usuário $USER..."

# Encerra o servidor de uma instalação anterior antes de substituir os arquivos.
if [[ -x "$LAUNCHER" ]]; then
  "$LAUNCHER" --stop >/dev/null 2>&1 || true
elif [[ -f "$STATE_DIR/server.pid" ]]; then
  raw_pid="$(<"$STATE_DIR/server.pid")" || raw_pid=""
  pid="${raw_pid//[^0-9]/}"
  if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
    cmd="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    if [[ "$cmd" == *"$APP_DIR/app/server.py"* || "$cmd" == *"${APP_ID}/app/server.py"* ]]; then
      kill "$pid" 2>/dev/null || true
      sleep 0.3
      kill -0 "$pid" 2>/dev/null && kill -9 "$pid" 2>/dev/null || true
    fi
  fi
fi

# Instala o aplicativo (substitui somente a cópia instalada, nunca o projeto).
install -d -m 0755 "$BIN_DIR" "$APPLICATIONS_DIR" "$ICONS_DIR"
rm -rf -- "$APP_DIR"
install -d -m 0755 "$APP_DIR"
cp -R -- "$APP_SRC" "$APP_DIR/app"
find "$APP_DIR/app" -type d -name "__pycache__" -prune -exec rm -rf -- {} +
find "$APP_DIR/app" -type f -name "*.pyc" -delete 2>/dev/null || true
chmod 0644 "$APP_DIR/app/server.py"

# Extensão Live Core embutida (fork do Hanabi com nome próprio).
LIVECORE_SRC="$APP_DIR/app/live-core/live-core@vesper-studio"
EXTENSIONS_DIR="$DATA_HOME/gnome-shell/extensions"
USER_SCHEMAS_DIR="$DATA_HOME/glib-2.0/schemas"
if [[ -f "$LIVECORE_SRC/metadata.json" ]]; then
  install -d -m 0755 "$EXTENSIONS_DIR" "$USER_SCHEMAS_DIR"
  livecore_was_installed=0
  [[ -f "$EXTENSIONS_DIR/live-core@vesper-studio/metadata.json" ]] && livecore_was_installed=1
  rm -rf -- "$EXTENSIONS_DIR/live-core@vesper-studio"
  cp -R -- "$LIVECORE_SRC" "$EXTENSIONS_DIR/live-core@vesper-studio"
  if [[ -f "$LIVECORE_SRC/io.github.rgnldo.vesper.live-core.gschema.xml" ]]; then
    cp -- "$LIVECORE_SRC/io.github.rgnldo.vesper.live-core.gschema.xml" "$USER_SCHEMAS_DIR/"
  fi
  if command -v glib-compile-schemas >/dev/null 2>&1; then
    glib-compile-schemas "$USER_SCHEMAS_DIR" >/dev/null 2>&1 || true
  fi
  if (( livecore_was_installed )); then
    echo "Extensão Live Core atualizada (as mudanças de código valem após relogin)."
  else
    echo "Extensão Live Core instalada (será carregada após relogin)."
  fi
fi

# Comandos e desinstalador.
install -m 0755 "$BIN_SRC/vesper-studio" "$LAUNCHER"
install -m 0755 "$BIN_SRC/vesper-studio-uninstall" "$UNINSTALLER"

# Papel de parede dinâmico do Bluefin no GNOME Shell 51: os XMLs NN-bluefin.xml
# da imagem não têm declaração <?xml?> e o Shell 51 falha ao carregá-los como
# text/plain. O utilitário mantém uma cópia normalizada (mês + hemisfério) e o
# timer diário a atualiza; papéis de parede pessoais nunca são sobrescritos.
WALLPAPER_HELPER="$BIN_DIR/bluefin-wallpaper-fixed"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
if [[ -f "$BIN_SRC/bluefin-wallpaper-fixed" ]]; then
  install -m 0755 "$BIN_SRC/bluefin-wallpaper-fixed" "$WALLPAPER_HELPER"
  install -d -m 0755 "$SYSTEMD_USER_DIR"
  cat >"$SYSTEMD_USER_DIR/bluefin-wallpaper-fixed.service" <<EOF
[Unit]
Description=Bluefin dynamic wallpaper normalized for GNOME Shell 51
After=graphical-session.target

[Service]
Type=oneshot
ExecStart=$WALLPAPER_HELPER

[Install]
WantedBy=graphical-session.target
EOF
  cat >"$SYSTEMD_USER_DIR/bluefin-wallpaper-fixed.timer" <<'EOF'
[Unit]
Description=Keep the Bluefin dynamic wallpaper normalized (daily)

[Timer]
OnStartupSec=20s
OnUnitActiveSec=1d
Persistent=true

[Install]
WantedBy=timers.target
EOF
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    systemctl --user enable --now bluefin-wallpaper-fixed.timer >/dev/null 2>&1 || true
    systemctl --user start bluefin-wallpaper-fixed.service >/dev/null 2>&1 || true
  fi
  echo "Papel de parede do Bluefin: utilitário e timer diário instalados."
fi

# Ícone para o menu de aplicativos (SVG + PNGs em todos os tamanhos usados
# pelo GNOME; alguns componentes não resolvem o SVG sozinho).
install -m 0644 "$APP_SRC/static/icon.svg" "$ICON_FILE"
for png_size in 48 64 128 256 512; do
  png_src="$APP_SRC/static/icons/icon-${png_size}.png"
  png_dir="$DATA_HOME/icons/hicolor/${png_size}x${png_size}/apps"
  if [[ -f "$png_src" ]]; then
    install -d -m 0755 "$png_dir"
    install -m 0644 "$png_src" "$png_dir/$APP_ID.png"
  fi
done

# Atalho no menu de aplicativos. Exec usa caminho absoluto para não depender do PATH.
cat >"$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=$APP_NAME
GenericName=Gerenciador de temas e papéis de parede
Comment=Gerencie temas do GNOME e a rotação de papéis de parede no Bluefin
Exec="$LAUNCHER"
Icon=$APP_ID
Terminal=false
Categories=Settings;DesktopSettings;
Keywords=theme;wallpaper;temas;wallpaper;papel-de-parede;bluefin;gnome;
StartupNotify=true
StartupWMClass=$APP_ID
EOF
chmod 0644 "$DESKTOP_FILE"

if command -v desktop-file-validate >/dev/null 2>&1; then
  if ! desktop-file-validate "$DESKTOP_FILE" >/dev/null 2>&1; then
    echo "Aviso: o atalho do menu não passou na validação de desktop-file-validate." >&2
  fi
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
fi

# Sem index.theme no diretório do usuário, -t trata hicolor como tema e
# atualiza o cache (sem isso o ícone do app não aparece no GNOME). O GNOME 51
# usa o cache do GTK 4; o gtk3 fica como fallback para ambientes antigos.
for icon_cache_tool in gtk4-update-icon-cache gtk-update-icon-cache; do
  if command -v "$icon_cache_tool" >/dev/null 2>&1; then
    "$icon_cache_tool" -f -t "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
  fi
done

echo
echo "$APP_NAME instalado com sucesso."
echo "  Aplicativo : $APP_DIR"
echo "  Comando    : $LAUNCHER"
echo "  Desinstalar: $UNINSTALLER"
echo
echo "Abra pelo menu de aplicativos (\"$APP_NAME\") ou execute: vesper-studio"
echo "Para desinstalar: vesper-studio-uninstall"
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo
  echo "Aviso: $BIN_DIR não está no PATH desta sessão; use o caminho completo do comando"
  echo "ou adicione ~/.local/bin ao PATH."
fi
