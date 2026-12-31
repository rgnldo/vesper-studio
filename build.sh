#!/usr/bin/env bash
# Vesper — build no fluxo ArrumAI: React/Vite + Tauri/Rust + AppImage (runtime
# type2 + mksquashfs zstd). Os artefatos saem no mesmo padrão das versões
# anteriores, em dist/:
#   Vesper-<versão>-x86_64.AppImage
#   Vesper-<versão>-x86_64.AppImage.sha256
#   Vesper-<versão>-x86_64.AppImage.zsync   (com updateinformation embutida)
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD

VERSION="$(python3 -c 'import ast; t=ast.parse(open("app/server.py").read()); print(next(n.value.value for n in t.body if isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id=="VERSION" for a in n.targets)))')"
NAME="Vesper-$VERSION-x86_64.AppImage"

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
mkdir -p "$work/AppDir/server" "$root/dist"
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

# O AppManager/AppImageUpdate atualiza o AppImage pelo zsync da release; a URL
# fica embutida na seção ELF .upd_info do runtime (como o appimagetool faria).
command -v zsyncmake >/dev/null || { echo "Instale o pacote zsync para gerar o .zsync da release" >&2; exit 1; }
UPD_INFO="gh-releases-zsync|rgnldo|vesper-studio|latest|*x86_64.AppImage.zsync"
# A gravação é in-place (o runtime mantém o mesmo tamanho): reescrever o ELF
# com objcopy mudaria o offset onde o runtime procura a imagem squashfs.
python3 - "$work/runtime" "$UPD_INFO" <<'PY'
import pathlib, struct, sys
path = pathlib.Path(sys.argv[1])
info = sys.argv[2].encode("utf-8")
data = bytearray(path.read_bytes())
if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
    raise SystemExit("runtime AppImage não é um ELF64 little-endian")
e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
e_shnum = struct.unpack_from("<H", data, 0x3C)[0]
e_shstrndx = struct.unpack_from("<H", data, 0x3E)[0]

def section(index):
    offset = e_shoff + index * e_shentsize
    name_idx = struct.unpack_from("<I", data, offset)[0]
    sh_offset, sh_size = struct.unpack_from("<QQ", data, offset + 0x18)
    return name_idx, sh_offset, sh_size

_, str_off, str_size = section(e_shstrndx)
names = bytes(data[str_off:str_off + str_size])
found = None
for index in range(e_shnum):
    name_idx, sh_offset, sh_size = section(index)
    end = names.index(b"\0", name_idx)
    if names[name_idx:end] == b".upd_info":
        found = (sh_offset, sh_size)
        break
if found is None:
    raise SystemExit("seção .upd_info ausente no runtime AppImage")
offset, size = found
if len(info) >= size:
    raise SystemExit("updateinformation longa demais para .upd_info")
data[offset:offset + size] = info + b"\0" * (size - len(info))
path.write_bytes(data)
PY

(cd "$work/AppDir" && mksquashfs . ../fs -noappend -all-root -comp zstd -no-progress -processors 2 >/dev/null)
cat "$work/runtime" "$work/fs" > "$root/dist/$NAME"
chmod +x "$root/dist/$NAME"

# .zsync com URL absoluta do download na release correspondente.
zsyncmake -u "https://github.com/rgnldo/vesper-studio/releases/download/v$VERSION/$NAME" \
    -o "$root/dist/$NAME.zsync" "$root/dist/$NAME"
rm -f "$root/$NAME.zsync"

# Valida o cabeçalho antes de publicar: um zsync HTML/redirect ou sem URL
# absoluta é aceito pelo GitHub como asset, mas o AppManager o reporta como
# "zsync malformado" apenas durante a atualização.
python3 - "$root/dist/$NAME" "$root/dist/$NAME.zsync" "$VERSION" <<'PY'
import pathlib, re, sys
app, zsync = map(pathlib.Path, sys.argv[1:3])
version = sys.argv[3]
raw = zsync.read_bytes()
if b"\n\n" not in raw:
    raise SystemExit("zsync inválido: separador do cabeçalho ausente")
header, payload = raw.split(b"\n\n", 1)
text = header.decode("ascii", "strict")
expected = {
    "Filename": app.name,
    "Length": str(app.stat().st_size),
    "URL": f"https://github.com/rgnldo/vesper-studio/releases/download/v{version}/{app.name}",
}
if not text.startswith("zsync: ") or not payload:
    raise SystemExit("zsync inválido: assinatura ou dados ausentes")
for key, value in expected.items():
    if not re.search(rf"^{key}: {re.escape(value)}$", text, re.MULTILINE):
        raise SystemExit(f"zsync inválido: {key} não corresponde ao AppImage")
PY

# .sha256 no mesmo formato dos releases anteriores (nome relativo em dist/).
(cd dist && sha256sum "$NAME" > "$NAME.sha256")

# Remove artefatos antigos sem versão na raiz (fluxo anterior).
rm -f "$root/Vesper-x86_64.AppImage" "$root/SHA256SUMS"
echo "AppImage: $root/dist/$NAME"
cat "$root/dist/$NAME.sha256"
