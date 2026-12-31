"""Ambiente para processos filhos do sistema quando o Vesper roda do AppImage.

O bootloader do PyInstaller (onedir) injeta a pasta `_internal` no
`LD_LIBRARY_PATH` do processo e guarda o valor anterior em
`LD_LIBRARY_PATH_ORIG`. Filhos do sistema (gnome-shell, gsettings, dconf,
gresource, gnome-extensions, ffmpeg...) herdavam esse caminho, carregavam
bibliotecas empacotadas incompatíveis e falhavam — por exemplo,
`gnome-shell --version` morria com erro de símbolo e o Vesper lia "GNOME 3".

`external_env()` devolve uma cópia do ambiente com o `LD_LIBRARY_PATH`
original restaurado (ou sem a pasta empacotada, quando o `_ORIG` não existe).
Fora do PyInstaller o ambiente é devolvido como está.
"""

from __future__ import annotations

import os
import sys


def external_env() -> dict[str, str]:
    env = os.environ.copy()
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is not None:
        if original:
            env["LD_LIBRARY_PATH"] = original
        else:
            env.pop("LD_LIBRARY_PATH", None)
        return env
    if not getattr(sys, "frozen", False):
        return env
    meipass = getattr(sys, "_MEIPASS", "") or ""
    current = env.get("LD_LIBRARY_PATH", "")
    if not current:
        return env
    kept = [
        part
        for part in current.split(os.pathsep)
        if part and not (meipass and os.path.abspath(part).startswith(os.path.abspath(meipass)))
    ]
    if kept:
        env["LD_LIBRARY_PATH"] = os.pathsep.join(kept)
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env
