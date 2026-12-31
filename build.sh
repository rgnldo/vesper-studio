#!/usr/bin/env bash
# Vesper — build no fluxo ArrumAI: React/Vite + Tauri/Rust + AppImage (runtime
# type2 + mksquashfs zstd) e SHA256SUMS. O backend Python ainda é embutido como
# sidecar (Fase 2 da conversão porta as rotas /api/* para comandos Tauri).
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD

# 1. Interface (React + TypeScript + Vite) -> app/static
if [[ ! -d node_modules ]]; then
    npm ci
fi
npm run build

# 2. Backend Python congelado (PyInstaller onedir) -> serve de sidecar
python3 -m PyInstaller --noconfirm --clean --onedir \
    --name vesper-studio --paths app --hidden-import server --hidden-import tweaks --hidden-import authorial_themes \
    --hidden-import PIL.Image --hidden-import PIL.ImageOps --hidden-import certifi \
    --add-data "$root/app/static:static" --add-data "$root/app/live-core:live-core" \
    --add-data "$root/app/themes:themes" --add-data "$root/app/blur-my-shell:blur-my-shell" \
    --distpath build/frozen --workpath build/pyinstaller --specpath build \
    packaging/launcher.py

# 3. Binário Tauri (Rust) em release — janela nativa que sobe o sidecar
(cd src-tauri && cargo build --release --locked --features custom-protocol)
binary="$root/src-tauri/target/release/vesper"
if [[ ! -x "$binary" ]]; then
    echo "Binário Tauri não encontrado: $binary" >&2
    exit 1
fi

# 4. AppImage: AppRun (Tauri) + backend + ícones/desktop + runtime type2
work=$(mktemp -d "$root/.build-XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/AppDir/server"
cp "$binary" "$work/AppDir/AppRun"
cp -a build/frozen/vesper-studio/. "$work/AppDir/server/"
cp LICENSE NOTICE.md "$work/AppDir/"
cp packaging/vesper-studio.desktop "$work/AppDir/vesper-studio.desktop"
mkdir -p "$work/AppDir/usr/share/icons/hicolor"
for png in 48 64 128 256 512; do
    install -Dm0644 "app/static/icons/icon-$png.png" \
        "$work/AppDir/usr/share/icons/hicolor/${png}x${png}/apps/vesper-studio.png"
done
install -Dm0644 app/static/icon.svg "$work/AppDir/usr/share/icons/hicolor/scalable/apps/vesper-studio.svg"
cp app/static/icon.svg "$work/AppDir/vesper-studio.svg"
ln -s vesper-studio.svg "$work/AppDir/.DirIcon"
cp packaging/vesper-studio.appdata.xml "$work/AppDir/usr/share/metainfo/" 2>/dev/null || true

if [[ -n ${AURA_RUNTIME:-} ]]; then
    cp "$AURA_RUNTIME" "$work/runtime"
else
    curl -fsSL https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64 \
        -o "$work/runtime"
fi
echo '617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46  runtime' | (cd "$work" && sha256sum -c -)

(cd "$work/AppDir" && mksquashfs . ../fs -noappend -all-root -comp zstd -no-progress -processors 2 >/dev/null)
cat "$work/runtime" "$work/fs" > "$root/Vesper-x86_64.AppImage"
chmod +x "$root/Vesper-x86_64.AppImage"
(cd "$root" && sha256sum Vesper-x86_64.AppImage > SHA256SUMS)
echo "AppImage: $root/Vesper-x86_64.AppImage"
cat "$root/SHA256SUMS"
