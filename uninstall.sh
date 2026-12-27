#!/usr/bin/env bash
# Atalho na raiz do projeto para o desinstalador do Vesper.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "$SCRIPT_DIR/bin/vesper-studio-uninstall" "$@"
