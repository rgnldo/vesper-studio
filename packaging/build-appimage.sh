#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[[ "$(uname -m)" == x86_64 ]] || { echo "Only x86_64 is supported" >&2; exit 1; }
PYTHON="${PYTHON:-python3}"
VERSION="$("$PYTHON" -c 'import ast; t=ast.parse(open("app/server.py").read()); print(next(n.value.value for n in t.body if isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id=="VERSION" for a in n.targets)))')"
mkdir -p build dist
"$PYTHON" -m PyInstaller --noconfirm --clean --onedir \
    --name vesper-studio --paths app --hidden-import server --hidden-import tweaks \
    --hidden-import PIL.Image --hidden-import PIL.ImageOps \
    --add-data "$ROOT/app/static:static" --add-data "$ROOT/app/live-core:live-core" \
    --distpath build/frozen --workpath build/pyinstaller --specpath build \
    packaging/launcher.py
APPDIR="$ROOT/build/Vesper.AppDir"
if [[ -e "$APPDIR" ]]; then
    echo "Remove build/Vesper.AppDir before rebuilding (or use a clean checkout)." >&2
    exit 1
fi
mkdir -p "$APPDIR/usr/vesper"
cp -a build/frozen/vesper-studio/. "$APPDIR/usr/vesper/"
mkdir -p "$APPDIR/usr/vesper/licenses"
"$PYTHON" - "$APPDIR/usr/vesper/licenses" <<'PY'
import importlib.metadata, pathlib, shutil, sys, sysconfig
destination = pathlib.Path(sys.argv[1])
for name in ("pillow", "pyinstaller"):
    package = importlib.metadata.distribution(name)
    for entry in package.files or []:
        if ".dist-info/" in str(entry):
            source = pathlib.Path(package.locate_file(entry))
            if source.is_file():
                target = destination / str(entry)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
python_license = pathlib.Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
if not python_license.exists():
    raise SystemExit("Python LICENSE.txt missing; include the PSF license before distribution")
shutil.copy2(python_license, destination / "Python-LICENSE.txt")
PY
cp packaging/AppRun "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun"
cp packaging/vesper-studio.desktop "$APPDIR/"
cp app/static/icon.svg "$APPDIR/vesper-studio.svg"
ln -s vesper-studio.svg "$APPDIR/.DirIcon"
mkdir -p "$APPDIR/usr/share/metainfo"
cp packaging/vesper-studio.appdata.xml "$APPDIR/usr/share/metainfo/"
cp LICENSE NOTICE.md "$APPDIR/"
# Hash runtime bytes as well as relative paths, independent of the checkout path.
"$PYTHON" - "$APPDIR" <<'PY'
import hashlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
digest = hashlib.sha256()
for path in sorted((root / "usr/vesper").rglob("*")):
    if path.is_file():
        digest.update(str(path.relative_to(root)).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
(root / "build-id").write_text(digest.hexdigest() + "\n")
PY
TOOL="${APPIMAGETOOL:-$ROOT/build/appimagetool-x86_64.AppImage}"
if [[ ! -f "$TOOL" ]]; then
    curl --fail --location --retry 3 \
        https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage \
        --output "$TOOL"
fi
# Pin tool bytes even though upstream's download URL is a moving release.
echo "e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03  $TOOL" | sha256sum --check
chmod +x "$TOOL"
# O AppManager do usuário atualiza AppImages por zsync; sem updateinformation
# embutida e sem asset .zsync na release, a atualização falha silenciosamente.
command -v zsyncmake >/dev/null || { echo "Instale o pacote zsync para gerar o .zsync da release" >&2; exit 1; }
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" -u "gh-releases-zsync|rgnldo|vesper-studio|latest|*x86_64.AppImage.zsync" \
    "$APPDIR" "$ROOT/dist/Vesper-$VERSION-x86_64.AppImage"
# appimagetool grava URL relativa no .zsync; o atualizador precisa da URL
# absoluta do download na release correspondente.
zsyncmake -u "https://github.com/rgnldo/vesper-studio/releases/download/v$VERSION/Vesper-$VERSION-x86_64.AppImage" \
    -o "$ROOT/dist/Vesper-$VERSION-x86_64.AppImage.zsync" \
    "$ROOT/dist/Vesper-$VERSION-x86_64.AppImage"
rm -f "$ROOT/Vesper-$VERSION-x86_64.AppImage.zsync"
# Valida o cabeçalho antes de publicar. Um zsync HTML/redirect ou sem URL
# absoluta é aceito pelo GitHub como asset, mas o AppManager o reporta como
# "zsync malformado" apenas durante a atualização.
ZSYNC="$ROOT/dist/Vesper-$VERSION-x86_64.AppImage.zsync"
grep -Fqx "zsync: 0.8.0" "$ZSYNC" ||
    { echo "zsync inválido: cabeçalho ausente" >&2; exit 1; }
grep -Fqx "URL: https://github.com/rgnldo/vesper-studio/releases/download/v$VERSION/Vesper-$VERSION-x86_64.AppImage" "$ZSYNC" ||
    { echo "zsync inválido: URL não absoluta ou incorreta" >&2; exit 1; }
python3 - "$ROOT/dist/Vesper-$VERSION-x86_64.AppImage" "$ZSYNC" <<'PY'
import pathlib, re, sys
app, zsync = map(pathlib.Path, sys.argv[1:])
text = zsync.read_bytes().split(b"\n\n", 1)[0].decode("ascii", "strict")
match = re.search(r"^Length: (\d+)$", text, re.MULTILINE)
if not match or int(match.group(1)) != app.stat().st_size:
    raise SystemExit("zsync inválido: Length não corresponde ao AppImage")
PY
(cd dist && sha256sum "Vesper-$VERSION-x86_64.AppImage" > "Vesper-$VERSION-x86_64.AppImage.sha256")
