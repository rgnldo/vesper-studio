# Origin and licenses

Vesper Studio is a continuation/rebranding of the user-provided
Bluefin Live Studio 1.0.11 source snapshot (2026-12-26), published by rgnldo.
The original workflow and feature documentation is preserved in `docs/LEGACY.md`.

The bundled live-background extension and renderer derive from
[Hanabi](https://github.com/jeffshee/gnome-ext-hanabi), by Jeff Shee and
contributors, licensed under GNU GPL version 3 or later. Existing SPDX notices,
upstream identifiers used internally and attribution must be preserved.
Vesper changes are distributed under GPL-3.0-or-later; see `LICENSE`.

The runtime uses Python (PSF license), PyInstaller (GPL with the bootloader
exception) and Pillow (HPND). Their installed package metadata/licenses are
included by the build script. AppImage tools are build-time dependencies.

The embedded Blur my Shell clone (`app/blur-my-shell/blur-my-shell@aunetx/`)
is a copy of the system extension by aunetx and contributors, licensed under
GNU GPL version 3 or later; its LICENSE, locale and sources are kept
unmodified. `app/blur-my-shell/preset.dconf` is a dconf export of the user's
current Blur my Shell configuration (panel, overview, popups, lock screen and
app folders), without personal or account data.

The authorial theme catalog (`app/themes/`) and generator
(`app/authorial_themes.py`) are original Vesper code. The palettes are named
after public color schemes (Nord, Catppuccin) and an original glass style
(Liquid Glass); only color values were used, no third-party theme files.

GNOME, GTK, GStreamer and GNOME Tweaks are independent projects, not endorsed by
Vesper. Wallpaper catalogs, downloaded themes and external packages are not
included in the source snapshot or AppImage; their respective terms apply.
No personal wallpaper files or local user settings are distributed.
