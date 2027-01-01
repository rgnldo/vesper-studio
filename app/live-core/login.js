// One-shot GNOME autostart. No timer or renderer dependency.
const {Gio, GLib} = imports.gi;
const root = GLib.path_get_dirname(imports.system.programPath);
const config = JSON.parse(new TextDecoder().decode(GLib.file_get_contents(`${root}/login.json`)[1]));
const owner = Gio.DBus.session.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
    'org.freedesktop.DBus', 'GetNameOwner', new GLib.Variant('(s)', ['org.gnome.SessionManager']),
    null, Gio.DBusCallFlags.NONE, 3000, null)?.deepUnpack()[0];
const session = `${Gio.DBus.session.get_guid()}:${owner}`;
const stamp = `${root}/last-login`;
if (GLib.file_test(stamp, GLib.FileTest.EXISTS) &&
    new TextDecoder().decode(GLib.file_get_contents(stamp)[1]) === session) {
    // Mantém o processo vivo brevemente para o escopo do systemd do GNOME
    // conseguir anexá-lo antes de sair.
    GLib.usleep(800000);
    imports.system.exit(0);
}

function next(items, current, mode = 0) {
    if (!items.length) return null;
    const index = items.indexOf(current);
    if (mode === 2) {
        const other = items.filter(item => item !== current);
        return other[Math.floor(Math.random() * other.length)] ?? null;
    }
    if (mode === 1) return items[index <= 0 ? items.length - 1 : index - 1];
    return items[(index + 1) % items.length];
}

if (config.images) {
    const bg = new Gio.Settings({schema_id: 'org.gnome.desktop.background'});
    const files = config.images.filter(path => GLib.file_test(path, GLib.FileTest.IS_REGULAR))
        .map(path => Gio.File.new_for_path(path).get_uri());
    const current = bg.get_string('picture-uri');
    // Respect a wallpaper changed outside Vesper.
    if (config.images.some(path => Gio.File.new_for_path(path).get_uri() === current) &&
        bg.get_string('picture-uri-dark') === current && files.length) {
        const uri = next(files, current);
        bg.delay();
        bg.set_string('picture-uri', uri);
        bg.set_string('picture-uri-dark', uri);
        bg.apply();
    }
}
Gio.Settings.sync();
const id = 'io.github.rgnldo.vesper.live-core';
if (config.videos && Gio.SettingsSchemaSource.get_default().lookup(id, true) &&
    new Gio.Settings({schema_id: 'org.gnome.shell'}).get_strv('enabled-extensions').includes('live-core@vesper-studio')) {
    const live = new Gio.Settings({schema_id: id});
    const path = live.get_string('change-wallpaper-directory-path');
    if (!live.get_boolean('change-wallpaper') && GLib.file_test(path, GLib.FileTest.IS_DIR)) {
        const dir = Gio.File.new_for_path(path);
        const children = dir.enumerate_children('standard::name,standard::type,standard::size',
            Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null);
        const files = [];
        let info;
        while ((info = children.next_file(null))) {
            const name = info.get_name();
            if (info.get_file_type() === Gio.FileType.REGULAR && info.get_size() > 0 &&
                !name.startsWith('.') && !name.includes('.tmp.') && /\.(mp4|mkv|webm|m4v|gif)$/i.test(name))
                files.push(dir.get_child(name).get_path());
        }
        children.close(null);
        const video = next(files.sort(), live.get_string('video-path'), live.get_int('change-wallpaper-mode'));
        if (video) live.set_string('video-path', video);
    }
}
Gio.Settings.sync();
GLib.file_set_contents(stamp, session);
// GNOME lança autostart via systemd scope; sair imediatamente gera
// "No PIDs left to attach to the scope's control group". Segura o processo
// por 1,2 s depois de aplicar as preferências.
GLib.usleep(1200000);
