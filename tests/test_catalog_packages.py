"""Pacotes do catálogo: extração com limites, instalação e remoção seguras."""
import io
import os
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server
import theme_packages as packages

AppError = server.AppError


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, body in files.items():
            bundle.writestr(name, body)


def make_tar(path, files, links=()):
    with tarfile.open(path, "w:xz") as bundle:
        for name, body in files.items():
            body = body.encode() if isinstance(body, str) else body
            info = tarfile.TarInfo(name)
            info.size = len(body)
            bundle.addfile(info, io.BytesIO(body))
        for name, target in links:
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            bundle.addfile(info)


class UnpackTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def unpack(self, archive):
        target = Path(tempfile.mkdtemp(dir=self.root))
        return target, packages.unpack(archive, target)

    def test_zip_wrapper_is_discovered_and_installers_are_ignored(self):
        archive = self.root / "Orchis.tar.zip"
        make_zip(archive, {
            "Orchis-dark/gtk-4.0/gtk.css": "a{}",
            "Orchis-dark/gtk-4.0/gtk-dark.css": "a{}",
            "Orchis-dark/install-gtk.sh": "rm -rf /",
            "Orchis-dark/vesper-theme.json": "{}",
            "__MACOSX/._junk": "x",
        })
        root, aliases = self.unpack(archive)
        self.assertFalse((root / "Orchis-dark/install-gtk.sh").exists())
        self.assertFalse((root / "Orchis-dark/vesper-theme.json").exists())
        found = packages.discover(root, archive.name, aliases)
        self.assertEqual([(name, kind) for _, name, kind in found], [("Orchis-dark", "themes")])

    def test_icon_and_cursor_roots_are_detected(self):
        archive = self.root / "pack.zip"
        make_zip(archive, {
            "Icons/index.theme": "[Icon Theme]\nDirectories=scalable",
            "Icons/scalable/apps/x.svg": "<svg/>",
            "Cursors/index.theme": "[Icon Theme]\nDirectories=cursors",
            "Cursors/cursors/left_ptr": b"Xcur" + b"\0" * 20,
        })
        root, aliases = self.unpack(archive)
        found = packages.discover(root, archive.name, aliases)
        self.assertEqual({(name, kind) for _, name, kind in found}, {("Icons", "icons"), ("Cursors", "icons")})

    def test_gtk3_only_or_broken_archives_are_rejected(self):
        archive = self.root / "old.zip"
        make_zip(archive, {"Old/gtk-3.0/gtk.css": "a{}"})
        root, aliases = self.unpack(archive)
        with self.assertRaises(ValueError):
            packages.discover(root, archive.name, aliases)
        with self.assertRaises(ValueError):
            packages.discover(root, "payload.exe", aliases)

    def test_tar_links_must_stay_inside_the_archive(self):
        archive = self.root / "bad.tar.xz"
        make_tar(archive, {"Theme/gnome-shell/gnome-shell.css": "a{}"},
                 [("Theme/gnome-shell/leak.css", "../../../etc/passwd")])
        with self.assertRaises(ValueError):
            self.unpack(archive)

    def test_internal_icon_aliases_are_restored(self):
        archive = self.root / "icons.tar.xz"
        make_tar(archive, {
            "Set/index.theme": "[Icon Theme]\nDirectories=scalable/apps",
            "Set/scalable/apps/real.svg": "<svg/>",
        }, [("Set/scalable/apps/alias.svg", "real.svg")])
        root, aliases = self.unpack(archive)
        alias = root / "Set/scalable/apps/alias.svg"
        self.assertTrue(alias.is_symlink())
        self.assertEqual(alias.read_text(), "<svg/>")
        self.assertEqual(packages.discover(root, archive.name, aliases)[0][2], "icons")

    def test_traversal_and_reserved_names_are_rejected(self):
        archive = self.root / "evil.zip"
        make_zip(archive, {"../outside": "x"})
        with self.assertRaises(ValueError):
            self.unpack(archive)
        archive = self.root / "Adwaita.zip"
        make_zip(archive, {"Adwaita/gtk-4.0/gtk.css": "a{}"})
        root, aliases = self.unpack(archive)
        with self.assertRaises(ValueError):
            packages.discover(root, archive.name, aliases)
        self.assertFalse(packages.valid_name("Adwaita"))
        self.assertTrue(packages.valid_name("Meu Tema"))


class DownloadPolicyTests(unittest.TestCase):
    def test_only_approved_origins_are_downloaded(self):
        self.assertTrue(packages.approved("https://files06.pling.com/api/files/download/x"))
        self.assertTrue(packages.approved("https://ocs-dl.fra1.cdn.digitaloceanspaces.com/x"))
        for url in ("http://files06.pling.com/x", "https://evil.example/x",
                    "https://files06.pling.com.evil.example/x", "https://user@files06.pling.com/x",
                    "https://files06.pling.com:8443/x"):
            self.assertFalse(packages.approved(url), url)

    def test_variants_exclude_paid_and_non_archives(self):
        row = {
            "downloadname1": "a.tar.xz", "downloadlink1": "https://files01.pling.com/a",
            "downloadprice1": "0", "downloadname2": "paid.zip",
            "downloadlink2": "https://files01.pling.com/b", "downloadprice2": "5",
            "downloadname3": "page.html", "downloadlink3": "https://files01.pling.com/c",
            "downloadprice3": 0,
        }
        self.assertEqual([name for name, _ in packages.variants(row)], ["a.tar.xz"])

    def test_download_resolves_file_by_id_and_limits_size(self):
        meta = {"status": "ok", "data": [{
            "id": 42, "typeid": 107, "downloadname1": "cursors.tar.xz",
            "downloadlink1": "https://files01.pling.com/a", "downloadprice1": "0"}]}

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        class Opener:
            def open(self, request, timeout):
                url = request.full_url if hasattr(request, "full_url") else request
                return Response(b"data" if "pling.com/a" in url else __import__("json").dumps(meta).encode())

        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "a"
            with patch.object(packages.urllib.request, "build_opener", return_value=Opener()):
                packages.download(42, "cursors.tar.xz", dest)
                self.assertEqual(dest.read_bytes(), b"data")
                with self.assertRaises(ValueError):
                    packages.download(42, "outro.zip", Path(temp) / "b")
                with self.assertRaises(ValueError):
                    packages.download(True, "cursors.tar.xz", Path(temp) / "c")
            with patch.object(packages, "MAX_UPLOAD", 2), \
                 patch.object(packages.urllib.request, "build_opener", return_value=Opener()):
                with self.assertRaises(ValueError):
                    packages.download(42, "cursors.tar.xz", Path(temp) / "d")


class InstallRemoveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.themes = self.home / "themes"
        self.icons = self.home / "icons"
        self.themes.mkdir()
        self.icons.mkdir()
        self.env = patch.dict(os.environ, {"XDG_DATA_HOME": str(self.home)})
        self.env.start()
        self.addCleanup(self.env.stop)
        for patch_args in (
            (server, "HOME", self.home),
            (server.authorial_manager, "INSTALL_DIR", self.themes),
            (server, "theme_search_dirs", lambda: [(self.themes, "Usuário")]),
            (server, "icon_search_dirs", lambda: [(self.icons, "Usuário")]),
            (server, "current_theme", lambda: {"icon_theme": "EmUso", "gtk_theme": ""}),
            (server, "build_state", lambda: {"ok": 1}),
            (server, "gtk_css_compatibility",
             lambda theme: {"compatible": True, "css_errors": 0, "reason": "ok"}),
            (server, "DRY_RUN", False),
        ):
            p = patch.object(*patch_args)
            p.start()
            self.addCleanup(p.stop)

    def test_import_installs_without_replacing_existing_sets(self):
        archive = self.home / "Meu Tema.zip"
        make_zip(archive, {
            "Meu Tema/gtk-4.0/gtk.css": "window{}",
            "Meu Tema/gtk-4.0/gtk-dark.css": "window{}",
            "Meu Tema/install-gtk.sh": "exit 1",
        })
        result = server.install_package(archive.name, lambda dest: dest.write_bytes(archive.read_bytes()))
        self.assertIn("Meu Tema", result["message"])
        self.assertEqual((self.themes / "Meu Tema/gtk-4.0/gtk.css").read_text(), "window{}")
        self.assertFalse((self.themes / "Meu Tema/install-gtk.sh").exists())
        with self.assertRaises(AppError) as caught:
            server.install_package(archive.name, lambda dest: dest.write_bytes(archive.read_bytes()))
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("Nada foi substituído", str(caught.exception))

    def test_incompatible_gtk_css_is_rejected_before_writing(self):
        archive = self.home / "Quebrado.zip"
        make_zip(archive, {
            "Quebrado/gtk-4.0/gtk.css": "window { color: notacolor; }",
            "Quebrado/gtk-4.0/gtk-dark.css": "window { color: notacolor; }",
        })
        reason = "Incompatível com GTK 4.24: 1 erro(s) de CSS em gtk.css, linha 1."
        with patch.object(server, "gtk_css_compatibility",
                          return_value={"compatible": False, "css_errors": 1, "reason": reason}):
            with self.assertRaises(AppError) as caught:
                server.install_package(archive.name, lambda dest: dest.write_bytes(archive.read_bytes()))
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("não foi instalado", str(caught.exception))
        self.assertEqual(list(self.themes.iterdir()), [])

    def test_incompatible_shell_theme_is_rejected_before_writing(self):
        archive = self.home / "Velho.tar.xz"
        make_tar(archive, {"Velho/gnome-shell/gnome-shell.css": "old{}"})
        with patch.object(server, "shell_theme_compatibility", return_value={"compatible": False}):
            with self.assertRaises(AppError):
                server.install_package(archive.name, lambda dest: dest.write_bytes(archive.read_bytes()))
        self.assertEqual(list(self.themes.iterdir()), [])

    def test_multi_theme_archive_rolls_back_if_copy_fails(self):
        archive = self.home / "pack.tar.xz"
        make_tar(archive, {
            "A/gtk-4.0/gtk.css": "a{}", "B/gtk-4.0/gtk.css": "b{}",
        })
        real = server.shutil.copytree
        calls = []

        def flaky(src, dst, *args, **kwargs):
            calls.append(dst)
            if len(calls) > 1:
                raise OSError("disk full")
            return real(src, dst, *args, **kwargs)

        with patch.object(server.shutil, "copytree", side_effect=flaky):
            with self.assertRaises(AppError):
                server.install_package(archive.name, lambda dest: dest.write_bytes(archive.read_bytes()))
        self.assertEqual(list(self.themes.iterdir()), [])

    def test_removal_only_trashes_unused_user_sets(self):
        (self.icons / "EmUso/cursors").mkdir(parents=True)
        (self.icons / "Removível").mkdir()
        (self.icons / "Removível/index.theme").write_text("[Icon Theme]\n")
        installed = {row["name"]: row for row in server.installed_packages()}
        self.assertEqual(installed["EmUso"]["reason"], "Em uso")
        self.assertEqual(installed["Removível"]["reason"], "")
        self.assertFalse(any(row["name"] in {"Adwaita", "hicolor"} for row in installed.values()))
        with patch.object(server, "run_cmd") as run:
            with self.assertRaises(AppError):
                server.remove_package(str(self.icons / "EmUso"))
            result = server.remove_package(str(self.icons / "Removível"))
        self.assertEqual(result["state"], {"ok": 1})
        run.assert_called_once_with(["gio", "trash", "--", str(self.icons / "Removível")])
        with self.assertRaises(AppError):
            server.remove_package("/etc")
        self.assertIn("lixeira", result["message"])
