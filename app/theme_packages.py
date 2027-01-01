"""Read local theme archives as data. Never run their installers."""
from pathlib import Path
import re
import shutil
import stat
import tarfile
import zipfile
import json
import time
import threading
import urllib.request
from urllib.parse import urlencode, urlparse


MAX_UPLOAD = 128 * 1024 * 1024
MAX_UNPACKED = 512 * 1024 * 1024
MAX_ENTRIES = 80000
SUFFIX = re.compile(r"\.(zip|tar(?:\.gz|\.bz2|\.xz)?|tgz|txz|tbz2)$", re.I)
RESERVED = {"adwaita", "adwaita-dark", "hicolor", "locolor", "default"}


def valid_name(name):
    return (bool(name.strip()) and not name.startswith(".") and name.casefold() not in RESERVED
            and not re.search(r"[/\\\x00-\x1f]", name) and len(name.encode()) <= 240)


def unpack(archive, root):
    """Extract regular files first; resolve internal icon aliases only afterwards."""
    total = 0
    aliases = []
    is_zip = zipfile.is_zipfile(archive)
    with (zipfile.ZipFile(archive) if is_zip else tarfile.open(archive, "r:*")) as bundle:
        entries = bundle.infolist() if is_zip else bundle
        for number, entry in enumerate(entries, 1):
            name = entry.filename if is_zip else entry.name
            size = entry.file_size if is_zip else entry.size
            total += size
            if number > MAX_ENTRIES or size < 0 or total > MAX_UNPACKED:
                raise ValueError("O pacote excede o limite de arquivos ou de 512 MB extraídos.")
            rel = Path(name)
            if rel.is_absolute() or ".." in rel.parts or "\\" in name or len(rel.parts) > 32:
                raise ValueError("Caminho inválido dentro do pacote.")
            if not rel.parts or rel.parts[0] == "__MACOSX" or rel.name in {"install-gtk.sh", "vesper-theme.json"}:
                continue
            dest = root / rel
            if (entry.is_dir() if is_zip else entry.isdir()):
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not is_zip and (entry.issym() or entry.islnk()):
                aliases.append((dest, (root if entry.islnk() else dest.parent) / entry.linkname))
                continue
            if not is_zip and not entry.isfile():
                raise ValueError("O pacote contém um arquivo especial.")
            with (bundle.open(entry) if is_zip else bundle.extractfile(entry)) as src:
                if is_zip and stat.S_ISLNK(entry.external_attr >> 16):
                    if size > 4096:
                        raise ValueError("Link inválido.")
                    aliases.append((dest, dest.parent / src.read().decode()))
                    continue
                with dest.open("xb") as out:
                    while chunk := src.read(1024 * 1024):
                        total += len(chunk)
                        if total > MAX_UNPACKED:
                            raise ValueError("O pacote excede o limite de 512 MB extraídos.")
                        out.write(chunk)
    for dest, link in aliases:
        target = link.resolve()
        if not target.is_relative_to(root) or target == root:
            raise ValueError("O pacote contém um link externo.")
        dest.symlink_to(target.relative_to(dest.parent, walk_up=True))
    for dest, _ in aliases:
        if not dest.is_file():
            raise ValueError("O pacote contém um link inválido.")
    return [dest for dest, _ in aliases]


def discover(root, filename, aliases):
    """Find installable roots, including variants under a common wrapper."""
    if not SUFFIX.search(filename):
        raise ValueError("Escolha um arquivo ZIP ou TAR.")
    candidates = set()
    for item in root.rglob("*"):
        if item.name in ("gtk-4.0", "gnome-shell", "cursors", "index.theme"):
            candidates.add(item.parent)
    found = []
    for folder in sorted(candidates, key=lambda path: len(path.parts)):
        if any(folder.is_relative_to(parent) for parent, _, _ in found):
            continue
        theme = any((folder / path).is_file() for path in ("gtk-4.0/gtk.css", "gnome-shell/gnome-shell.css"))
        cursors = folder / "cursors"
        has_cursor = False
        if cursors.is_dir():
            for cursor in cursors.iterdir():
                if cursor.is_file():
                    with cursor.open("rb") as stream:
                        if stream.read(4) == b"Xcur":
                            has_cursor = True
                            break
        icons = (folder / "index.theme").is_file() and any(
            path.suffix.lower() in (".svg", ".png", ".xpm") and path.is_file()
            for path in folder.rglob("*"))
        if not (theme or icons or has_cursor):
            continue
        name = SUFFIX.sub("", filename) if folder == root else folder.name
        if not valid_name(name):
            raise ValueError(f"Nome reservado ou inválido: {name}.")
        if any(link.is_relative_to(folder) and not link.resolve().is_relative_to(folder)
               for link in aliases):
            raise ValueError("O pacote faz referência a arquivos fora do conjunto.")
        found.append((folder, name, "themes" if theme else "icons"))
    if not found:
        raise ValueError("Nenhum tema GTK 4, Shell, ícone ou cursor instalável encontrado.")
    return found


API = "https://api.gnome-look.org/ocs/v1/content/data"
CATEGORIES = {"shell": 134, "gtk": 135, "icons": 132, "cursors": 107}
PAGE_SIZE = 12
_cache = {}
_lock = threading.Lock()


def approved(url):
    parsed = urlparse(url)
    host = parsed.hostname or ""
    return (parsed.scheme == "https" and parsed.port in (None, 443) and not parsed.username
            and (host == "api.gnome-look.org" or re.fullmatch(r"files\d+\.pling\.com", host)
                 or re.fullmatch(r"ocs-dl\.[a-z0-9-]+\.(cdn\.)?digitaloceanspaces\.com", host)))


class CatalogRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not approved(newurl):
            raise ValueError("O download exige um site externo. Consulte a página do autor.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    if not approved(url):
        raise ValueError("Origem de download não permitida.")
    request = urllib.request.Request(url, headers={"User-Agent": "Vesper-Studio/0.2"})
    return urllib.request.build_opener(CatalogRedirect()).open(request, timeout=25)


def metadata(url):
    with fetch(url) as response:
        data = json.loads(response.read(4 * 1024 * 1024))
    if not isinstance(data, dict) or data.get("status") != "ok" or not isinstance(data.get("data"), list):
        raise ValueError("Resposta inválida do GNOME-Look.")
    return data


def variants(row):
    for key, link in row.items():
        match = re.fullmatch(r"downloadlink(\d+)", key)
        if not match or not link or not approved(link):
            continue
        n = match.group(1)
        name = str(row.get("downloadname" + n) or "")
        if SUFFIX.search(name) and row.get("downloadprice" + n) in (0, "0", None, ""):
            yield name, link


def catalog(kind, page, search):
    if kind not in CATEGORIES or not 0 <= page < 500 or len(search) > 80:
        raise ValueError("Consulta inválida.")
    params = dict(categories=CATEGORIES[kind], sortmode="high", page=page,
                  pagesize=PAGE_SIZE, format="json")
    if search:
        params["search"] = search
    url = API + "?" + urlencode(params)
    with _lock:
        when, result = _cache.get(url, (0, None))
        if result and time.monotonic() - when < 300:
            return result
    response = metadata(url)
    items = []
    for row in response["data"]:
        if int(row["typeid"]) != CATEGORIES[kind]:
            continue
        picture = row.get("smallpreviewpic1") or row.get("previewpic1") or ""
        items.append(dict(id=int(row["id"]), name=str(row["name"])[:100],
                          author=str(row.get("personid") or "")[:70],
                          picture=picture if picture.startswith("https://images.pling.com/") else "",
                          files=list(dict.fromkeys(name for name, _ in variants(row)))))
    result = dict(items=items, total=int(response["totalitems"]), size=PAGE_SIZE)
    with _lock:
        if len(_cache) >= 32:
            _cache.pop(next(iter(_cache)))
        _cache[url] = (time.monotonic(), result)
    return result


def download(item_id, filename, destination):
    if type(item_id) is not int or item_id <= 0 or not isinstance(filename, str):
        raise ValueError("Selecione um pacote.")
    rows = metadata(f"{API}/{item_id}?format=json")["data"]
    if not rows or int(rows[0]["id"]) != item_id or int(rows[0]["typeid"]) not in CATEGORIES.values():
        raise ValueError("Item indisponível.")
    url = dict(variants(rows[0])).get(filename)
    if not url:
        raise ValueError("Arquivo indisponível. Consulte a página do autor.")
    with fetch(url) as response, destination.open("xb") as out:
        while chunk := response.read(1024 * 1024):
            if out.tell() + len(chunk) > MAX_UPLOAD:
                raise ValueError("O pacote ultrapassa 128 MB.")
            out.write(chunk)
