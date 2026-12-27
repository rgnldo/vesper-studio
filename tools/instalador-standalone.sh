#!/usr/bin/env bash
# Instalador único do Vesper (Vesper Studio).
# Este arquivo é gerado por release.sh: o pacote completo do webapp vem
# embutido (base64 + tar.gz) após a linha __PAYLOAD__, abaixo. Funciona
# offline: basta Python 3 e tar no sistema. Não usa sudo; instala apenas
# para o usuário atual e não altera temas nem papéis de parede.
#
# Uso:
#   ./instalador-vesper-studio.sh                  instala a versão embutida
#   ./instalador-vesper-studio.sh --download FONTE  baixa e instala outra versão
#       FONTE: URL http(s) do tarball, caminho do tarball local ou pasta do projeto
#   ./instalador-vesper-studio.sh --uninstall        remove o webapp instalado
#   -h | --help                                           mostra esta ajuda

set -euo pipefail

APP_UNINSTALLER="$HOME/.local/bin/vesper-studio-uninstall"

show_help() {
  cat <<'EOF'
Uso: ./instalador-vesper-studio.sh [OPÇÃO]

Sem opções, instala a versão embutida neste arquivo (não precisa de internet).

Opções:
  --download FONTE  Baixa e instala a partir de FONTE, em vez da versão embutida:
                    URL http(s) do tarball (.tar.gz), caminho do tarball local
                    ou pasta do projeto. A verificação SHA-256 é feita quando
                    houver um arquivo .sha256 junto ao pacote.
  --uninstall       Remove o webapp instalado (temas, papéis e XML de rotação
                    são preservados).
  -h, --help        Mostra esta ajuda.

Exemplos:
  ./instalador-vesper-studio.sh
  ./instalador-vesper-studio.sh --download https://exemplo.org/vesper-studio-v1.2.0.tar.gz
  ./instalador-vesper-studio.sh --download ~/Downloads/vesper-studio-v1.2.0.tar.gz
  ./instalador-vesper-studio.sh --uninstall
EOF
}

MODE="embedded"
DOWNLOAD_SOURCE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      show_help
      exit 0
      ;;
    --uninstall)
      MODE="uninstall"
      shift
      ;;
    --download)
      MODE="download"
      shift
      if [[ $# -gt 0 && "$1" != -* ]]; then
        DOWNLOAD_SOURCE="$1"
        shift
      fi
      ;;
    *)
      echo "Opção desconhecida: $1" >&2
      show_help >&2
      exit 2
      ;;
  esac
done

command -v python3 >/dev/null 2>&1 || { echo "Erro: Python 3 é necessário." >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "Erro: tar é necessário." >&2; exit 1; }

PAYLOAD_LINE="$(awk '/^__PAYLOAD__$/ {print NR + 1; exit}' "$0")"
if [[ -z "$PAYLOAD_LINE" ]]; then
  echo "Erro: payload não encontrado neste arquivo (arquivo corrompido?)." >&2
  exit 1
fi

TMP="$(mktemp -d "${TMPDIR:-/tmp}/bluefin-theme-installer.XXXXXX")"
trap 'rm -rf -- "$TMP"' EXIT

echo "Extraindo o webapp embutido..."
mkdir -p "$TMP/extract"
tail -n "+$PAYLOAD_LINE" "$0" | base64 -d | tar -xz -C "$TMP/extract"

shopt -s nullglob
entries=("$TMP/extract"/*)
if (( ${#entries[@]} == 1 )) && [[ -d "${entries[0]}" ]]; then
  ROOT="${entries[0]}"
else
  ROOT="$TMP/extract"
fi
[[ -f "$ROOT/install.sh" ]] || { echo "Erro: pacote embutido inválido." >&2; exit 1; }

case "$MODE" in
  embedded)
    bash "$ROOT/install.sh"
    ;;
  download)
    if [[ -n "$DOWNLOAD_SOURCE" ]]; then
      bash "$ROOT/install.sh" --download "$DOWNLOAD_SOURCE"
    else
      bash "$ROOT/install.sh" --download
    fi
    ;;
  uninstall)
    if [[ -x "$APP_UNINSTALLER" ]]; then
      exec "$APP_UNINSTALLER"
    fi
    bash "$ROOT/uninstall.sh"
    ;;
esac

# Importante: encerra explicitamente. O payload base64 vem depois deste
# ponto no mesmo arquivo e não é código bash válido.
exit $?
