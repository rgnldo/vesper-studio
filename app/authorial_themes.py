"""Temas autorais do Vesper: paletas JSON -> tema GNOME (Shell + GTK 4/libadwaita).

Modelo inspirado nos temas em JSON do Sonora e nos templates tokenizados do
Rewaita, mas autoral: cada tema do catálogo é um JSON com papéis semânticos
(background, foreground, surface, primary, ...). O gerador produz, para cada
tema, um diretório de tema comum do GNOME:

* gnome-shell/gnome-shell.css — o CSS padrão do GNOME Shell (extraído do
  gresource do sistema) recolorido pela paleta; a cobertura de classes fica em
  100% por construção (nada de template parcial);
* gtk-4.0/gtk.css e gtk-4.0/gtk-dark.css — camada GTK 4/libadwaita com
  @define-color e variáveis --* do libadwaita, sem substituir o layout;
* index.theme e vesper-theme.json (marcador do gerador).

Os temas são gravados em ~/.local/share/themes/<Nome> e passam a aparecer na
lista normal do Vesper (Shell compatível + camada GTK 4). Nada é aplicado
automaticamente.
"""

from __future__ import annotations

import colorsys
import functools
import json
import os
import re
import shutil
import html as html_lib
import subprocess
import tempfile
import time
from pathlib import Path

from child_env import external_env

APP_DIR = Path(__file__).resolve().parent
CATALOG_DIR = APP_DIR / "themes"
USER_CATALOG_DIR = (
    Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    / "vesper-studio"
    / "themes"
)
INSTALL_DIR = (
    Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local/share")) / "themes"
)
SHELL_GRESOURCE = Path("/usr/share/gnome-shell/gnome-shell-theme.gresource")
SHELL_STOCK_RESOURCE = "/org/gnome/shell/theme/gnome-shell-dark.css"

REQUIRED_ROLES = (
    "background",
    "foreground",
    "surface",
    "surface_alt",
    "headerbar",
    "sidebar",
    "muted_foreground",
    "border",
    "primary",
    "primary_foreground",
    "selection",
    "selection_foreground",
    "warning",
    "orange",
    "error",
    "success",
    "info",
)

_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 .+-]{1,60}$")

# Tokens de cor do CSS: #rgb, #rrggbb, rgb()/rgba() e as palavras white/black
# (transparent fica como está; white-space e afins não casam pelo lookaround).
_CSS_TOKEN = re.compile(
    r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^)]*\)|(?<![\w-])(?:white|black)(?![\w-])"
)

_VAR_MAP = {
    "--window-bg-color": "window_bg_color",
    "--window-fg-color": "window_fg_color",
    "--view-bg-color": "view_bg_color",
    "--view-fg-color": "view_fg_color",
    "--headerbar-bg-color": "headerbar_bg_color",
    "--headerbar-fg-color": "headerbar_fg_color",
    "--headerbar-backdrop-color": "headerbar_backdrop_color",
    "--popover-bg-color": "popover_bg_color",
    "--popover-fg-color": "popover_fg_color",
    "--dialog-bg-color": "dialog_bg_color",
    "--dialog-fg-color": "dialog_fg_color",
    "--card-bg-color": "card_bg_color",
    "--card-fg-color": "card_fg_color",
    "--sidebar-bg-color": "sidebar_bg_color",
    "--sidebar-fg-color": "sidebar_fg_color",
    "--sidebar-backdrop-color": "sidebar_backdrop_color",
    "--secondary-sidebar-bg-color": "secondary_sidebar_bg_color",
    "--secondary-sidebar-fg-color": "secondary_sidebar_fg_color",
    "--secondary-sidebar-backdrop-color": "secondary_sidebar_backdrop_color",
    "--accent-bg-color": "accent_bg_color",
    "--accent-fg-color": "accent_fg_color",
    "--destructive-bg-color": "destructive_bg_color",
    "--destructive-fg-color": "destructive_fg_color",
    "--success-bg-color": "success_bg_color",
    "--success-fg-color": "success_fg_color",
    "--warning-bg-color": "warning_bg_color",
    "--warning-fg-color": "warning_fg_color",
    "--error-bg-color": "error_bg_color",
    "--error-fg-color": "error_fg_color",
    "--shade-color": "shade_color",
    "--card-shade-color": "card_shade_color",
}


class AuthorialThemeError(ValueError):
    """Erro de catálogo, validação ou geração de tema autoral."""


# ---------------------------------------------------------------------------
# Cores (sRGB <-> OKLab, contraste WCAG)
# ---------------------------------------------------------------------------


def _parse_hex(value: object) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value.strip()):
        raise AuthorialThemeError(f"Cor inválida (esperado #RRGGBB): {value!r}")
    raw = value.strip()[1:]
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _srgb_linear(channel: float) -> float:
    c = channel / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_srgb(value: float) -> int:
    c = min(1.0, max(0.0, value))
    v = 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055
    return round(min(1.0, max(0.0, v)) * 255)


def _rgb_to_oklab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = (_srgb_linear(c) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (v ** (1 / 3) for v in (l, m, s))
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _oklab_to_rgb(lab: tuple[float, float, float]) -> tuple[int, int, int]:
    big_l, a, b = lab
    l_ = big_l + 0.3963377774 * a + 0.2158037573 * b
    m_ = big_l - 0.1055613458 * a - 0.0638541728 * b
    s_ = big_l - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bb = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return (_linear_srgb(r), _linear_srgb(g), _linear_srgb(bb))


def _mix_oklab(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    lab_a, lab_b = _rgb_to_oklab(a), _rgb_to_oklab(b)
    return _oklab_to_rgb(tuple(lab_a[i] + (lab_b[i] - lab_a[i]) * t for i in range(3)))


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = (_srgb_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = _luminance(a) + 0.05, _luminance(b) + 0.05
    return max(la, lb) / min(la, lb)


def _format_color(rgb: tuple[int, int, int], alpha: float = 1.0) -> str:
    if alpha >= 0.999:
        return "#%02x%02x%02x" % rgb
    text = f"{max(0.0, min(1.0, alpha)):.3f}".rstrip("0").rstrip(".")
    if text in ("", "0"):
        text = "0"
    return f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {text})"


def _parse_css_token(token: str) -> tuple[tuple[int, int, int], float]:
    if token == "white":
        return (255, 255, 255), 1.0
    if token == "black":
        return (0, 0, 0), 1.0
    if token.startswith("#"):
        raw = token[1:]
        if len(raw) == 3:
            raw = "".join(ch * 2 for ch in raw)
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)), 1.0
    numbers = re.findall(r"[0-9.]+", token)
    if len(numbers) < 3:
        raise AuthorialThemeError(f"Token de cor não reconhecido: {token!r}")
    rgb = tuple(min(255, max(0, round(float(n)))) for n in numbers[:3])
    alpha = float(numbers[3]) if len(numbers) > 3 else 1.0
    return rgb, max(0.0, min(1.0, alpha))


def _best_on(bg: tuple[int, int, int], candidates: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    """Escolhe o texto com maior contraste contra bg entre os candidatos."""
    best = candidates[0]
    best_ratio = -1.0
    for candidate in candidates:
        ratio = contrast_ratio(candidate, bg)
        if ratio > best_ratio:
            best, best_ratio = candidate, ratio
    return best


# ---------------------------------------------------------------------------
# Catálogo e validação
# ---------------------------------------------------------------------------


def _catalog_files() -> dict[str, tuple[Path, bool]]:
    """Mapa id ('familia/variante') -> (caminho, é_do_usuário). Usuário sobrescreve."""
    entries: dict[str, tuple[Path, bool]] = {}
    for root, is_user in ((CATALOG_DIR, False), (USER_CATALOG_DIR, True)):
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*/*.json")):
            if not path.is_file():
                continue
            entries[f"{path.parent.name}/{path.stem}"] = (path, is_user)
    return entries


def _load_definition(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AuthorialThemeError(f"Tema inválido ({path.name}): {exc}") from exc
    if not isinstance(data, dict):
        raise AuthorialThemeError(f"Tema inválido ({path.name}): esperado objeto JSON.")
    name = data.get("name")
    if (
        not isinstance(name, str)
        or not _NAME_RE.fullmatch(name)
        or ".." in name
        or name != name.strip()
    ):
        raise AuthorialThemeError(f"Nome de tema inválido: {name!r}")
    theme = data.get("theme")
    if not isinstance(theme, dict):
        raise AuthorialThemeError(f"Tema {name}: campo 'theme' ausente ou inválido.")
    for role in REQUIRED_ROLES:
        if role not in theme:
            raise AuthorialThemeError(f"Tema {name}: papel ausente: {role}")
        _parse_hex(theme[role])
    if data.get("appearance", "dark") not in ("dark", "light"):
        raise AuthorialThemeError(f"Tema {name}: appearance deve ser 'dark' ou 'light'.")
    translucency = data.get("translucency", 1.0)
    if not isinstance(translucency, (int, float)) or not 0.3 <= float(translucency) <= 1.0:
        raise AuthorialThemeError(f"Tema {name}: translucency deve ficar entre 0.3 e 1.0.")
    return data


def catalog_state() -> list[dict]:
    """Lista os temas autorais disponíveis (catálogo embutido + do usuário)."""
    result: list[dict] = []
    for theme_id, (path, is_user) in _catalog_files().items():
        try:
            data = _load_definition(path)
        except AuthorialThemeError:
            continue
        family, variant = theme_id.split("/", 1)
        theme = data["theme"]
        target = INSTALL_DIR / data["name"]
        result.append(
            {
                "id": theme_id,
                "family": family,
                "variant": variant,
                "name": data["name"],
                "author": data.get("author", "Vesper"),
                "appearance": data.get("appearance", "dark"),
                "description": data.get("description", ""),
                "user": is_user,
                "installed": (target / "gnome-shell" / "gnome-shell.css").is_file()
                and (target / "gtk-4.0" / "gtk.css").is_file(),
                "swatches": [
                    theme["background"],
                    theme["primary"],
                    theme["selection"],
                    theme["warning"],
                    theme["success"],
                    theme["error"],
                ],
            }
        )
    return result


# ---------------------------------------------------------------------------
# Shell: recoloração do CSS padrão do GNOME Shell
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def stock_shell_css() -> str:
    """CSS padrão (escuro) do GNOME Shell instalado, extraído do gresource."""
    try:
        res = subprocess.run(
            ["gresource", "extract", str(SHELL_GRESOURCE), SHELL_STOCK_RESOURCE],
            capture_output=True,
            text=True,
            timeout=15,
            env=external_env(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AuthorialThemeError(
            f"Não foi possível ler o tema padrão do GNOME Shell: {exc}"
        ) from exc
    if res.returncode != 0 or not res.stdout.strip():
        raise AuthorialThemeError(
            "CSS padrão do GNOME Shell ausente no gresource do sistema."
        )
    return res.stdout


def _hue_bucket(hue: float) -> str:
    if hue < 15 or hue >= 345:
        return "error"
    if hue < 38:
        return "orange"
    if hue < 70:
        return "warning"
    if hue < 165:
        return "success"
    if hue < 265:
        return "info"
    if hue < 310:
        return "primary"
    return "error"


@functools.lru_cache(maxsize=8)
def _stock_stats(css: str) -> dict:
    """Luminosidade de referência por faixa de matiz das cores coloridas do CSS."""
    counts: dict[str, int] = {}
    for match in _CSS_TOKEN.finditer(css):
        token = match.group(0)
        counts[token] = counts.get(token, 0) + 1
    buckets: dict[str, tuple[int, float]] = {}
    for token, count in counts.items():
        try:
            rgb, _alpha = _parse_css_token(token)
        except AuthorialThemeError:
            continue
        hue, lightness, saturation = colorsys.rgb_to_hls(*(c / 255.0 for c in rgb))
        if saturation < 0.12:
            continue
        bucket = _hue_bucket(hue * 360)
        total, weighted = buckets.get(bucket, (0, 0.0))
        buckets[bucket] = (total + count, weighted + lightness * count)
    return {"ref_l": {b: w / t for b, (t, w) in buckets.items() if t}}


def recolor_shell_css(css: str, definition: dict) -> str:
    """Recolore um CSS do Shell: neutras viram gradiente bg->fg; coloridas, papéis."""
    theme = definition["theme"]
    translucency = float(definition.get("translucency", 1.0) or 1.0)
    bg = _parse_hex(theme["background"])
    fg = _parse_hex(theme["foreground"])
    light_theme = _luminance(bg) > 0.5
    roles = {
        name: _parse_hex(theme[name])
        for name in ("orange", "warning", "error", "success", "info", "primary")
        if name in theme
    }
    ref_l = _stock_stats(css)["ref_l"]

    def replace(match: re.Match) -> str:
        token = match.group(0)
        rgb, alpha = _parse_css_token(token)
        hue, lightness, saturation = colorsys.rgb_to_hls(*(c / 255.0 for c in rgb))
        if saturation < 0.12:
            # Sombra translúcida (preto com alfa) em tema claro vira a cor de texto.
            if alpha < 1.0 and lightness < 0.08 and light_theme:
                out = fg
            else:
                out = _mix_oklab(bg, fg, lightness)
            # Translucidez (Liquid Glass) só nas superfícies escuras; texto fica opaco.
            out_alpha = alpha * translucency if (translucency < 1.0 and lightness < 0.55) else alpha
            return _format_color(out, out_alpha)
        bucket = _hue_bucket(hue * 360)
        base = roles.get(bucket, fg)
        bh, bl, bs = colorsys.rgb_to_hls(*(c / 255.0 for c in base))
        delta = lightness - ref_l.get(bucket, 0.5)
        nr, ng, nb = colorsys.hls_to_rgb(bh, min(1.0, max(0.0, bl + delta)), bs)
        return _format_color((round(nr * 255), round(ng * 255), round(nb * 255)), alpha)

    return _CSS_TOKEN.sub(replace, css)


# ---------------------------------------------------------------------------
# GTK 4 / libadwaita: camada de paleta (@define-color + variáveis --*)
# ---------------------------------------------------------------------------


def libadwaita_roles(definition: dict) -> dict[str, str]:
    """Cores nomeadas do libadwaita derivadas da paleta do tema."""
    theme = definition["theme"]
    translucency = float(definition.get("translucency", 1.0) or 1.0)
    colors = {role: _parse_hex(theme[role]) for role in REQUIRED_ROLES}
    bg, fg = colors["background"], colors["foreground"]
    dark = _luminance(bg) < 0.5

    def c(role: str) -> tuple[int, int, int]:
        return colors[role]

    def glass(role: str) -> str:
        return _format_color(c(role), translucency) if translucency < 1.0 else _format_color(c(role))

    shade = "rgba(0, 0, 0, 0.36)" if dark else "rgba(0, 0, 0, 0.12)"
    shade_strong = "rgba(0, 0, 0, 0.45)" if dark else "rgba(0, 0, 0, 0.20)"
    candidates = [
        fg,
        bg,
        c("primary_foreground"),
        c("selection_foreground"),
        (255, 255, 255),
        (0, 0, 0),
    ]
    error, success, warning = c("error"), c("success"), c("warning")
    return {
        "accent_color": _format_color(c("primary")),
        "accent_bg_color": _format_color(c("primary")),
        "accent_fg_color": _format_color(c("primary_foreground")),
        "window_bg_color": glass("background"),
        "window_fg_color": _format_color(fg),
        "view_bg_color": glass("background"),
        "view_fg_color": _format_color(fg),
        "headerbar_bg_color": glass("headerbar"),
        "headerbar_fg_color": _format_color(fg),
        "headerbar_backdrop_color": glass("headerbar"),
        "headerbar_border_color": _format_color(c("border")),
        "headerbar_shade_color": shade,
        "headerbar_darker_shade_color": shade_strong,
        "sidebar_bg_color": glass("sidebar"),
        "sidebar_fg_color": _format_color(fg),
        "sidebar_backdrop_color": glass("sidebar"),
        "sidebar_shade_color": shade,
        "secondary_sidebar_bg_color": glass("sidebar"),
        "secondary_sidebar_fg_color": _format_color(fg),
        "secondary_sidebar_backdrop_color": glass("sidebar"),
        "secondary_sidebar_shade_color": shade,
        "card_bg_color": glass("surface"),
        "card_fg_color": _format_color(fg),
        "card_shade_color": shade,
        "dialog_bg_color": glass("surface"),
        "dialog_fg_color": _format_color(fg),
        "popover_bg_color": glass("surface"),
        "popover_fg_color": _format_color(fg),
        "popover_shade_color": shade,
        "thumbnail_bg_color": glass("surface_alt"),
        "thumbnail_fg_color": _format_color(fg),
        "shade_color": shade,
        "scrollbar_outline_color": glass("background"),
        "destructive_bg_color": _format_color(error),
        "destructive_fg_color": _format_color(_best_on(error, candidates)),
        "destructive_color": _format_color(error),
        "success_bg_color": _format_color(success),
        "success_fg_color": _format_color(_best_on(success, candidates)),
        "success_color": _format_color(success),
        "warning_bg_color": _format_color(warning),
        "warning_fg_color": _format_color(_best_on(warning, candidates)),
        "warning_color": _format_color(warning),
        "error_bg_color": _format_color(error),
        "error_fg_color": _format_color(_best_on(error, candidates)),
        "error_color": _format_color(error),
    }


def build_libadwaita_css(definition: dict) -> str:
    """Folha de estilo da camada GTK 4/libadwaita do tema autoral."""
    roles = libadwaita_roles(definition)
    lines = [
        f"/* Vesper — {definition['name']} (camada GTK 4/libadwaita; tema autoral) */",
    ]
    for name, value in roles.items():
        lines.append(f"@define-color {name} {value};")
    lines.append("")
    lines.append(":root {")
    for css_var, role in _VAR_MAP.items():
        if role in roles:
            lines.append(f"  {css_var}: {roles[role]};")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Ilustração de prévia (SVG) para os cartões do catálogo
# ---------------------------------------------------------------------------


def _mix_hex(a: str, b: str, t: float) -> str:
    return _format_color(_mix_oklab(_parse_hex(a), _parse_hex(b), t))


def preview_svg(definition: dict) -> str:
    """Mini janela do tema: barra de título, sidebar, cartões e controles."""
    palette = definition["theme"]
    name = html_lib.escape(str(definition.get("name", "Vesper")))
    bg = palette["background"]
    surface = palette["surface"]
    surface_alt = palette["surface_alt"]
    header = palette["headerbar"]
    sidebar = palette["sidebar"]
    muted = palette["muted_foreground"]
    border = palette["border"]
    primary = palette["primary"]
    on_primary = palette["primary_foreground"]
    selection = palette["selection"]
    on_selection = palette["selection_foreground"]
    warning, error, success, info = (
        palette["warning"], palette["error"], palette["success"], palette["info"]
    )
    line = _mix_hex(palette["foreground"], surface, 0.45)
    faint = _mix_hex(palette["foreground"], surface, 0.72)

    def bar(x, y, w, h, fill, opacity=1.0):
        op = f' opacity="{opacity}"' if opacity < 1.0 else ""
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2:.1f}" fill="{fill}"{op}/>'

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" role="img" aria-label="Prévia do tema {name}">',
        f'<rect width="320" height="200" rx="14" fill="{bg}"/>',
        # barra de título + controles de janela
        f'<path d="M0 14a14 14 0 0 1 14-14h292a14 14 0 0 1 14 14v16H0z" fill="{header}"/>',
        f'<circle cx="18" cy="15" r="4.5" fill="{error}"/>',
        f'<circle cx="32" cy="15" r="4.5" fill="{warning}"/>',
        f'<circle cx="46" cy="15" r="4.5" fill="{success}"/>',
        bar(118, 11, 84, 8, muted, 0.9),
        # sidebar
        f'<rect x="0" y="30" width="86" height="170" fill="{sidebar}"/>',
        f'<rect x="10" y="42" width="66" height="22" rx="7" fill="{selection}"/>',
        bar(18, 50, 34, 6, on_selection, 0.95),
        bar(18, 78, 44, 6, muted, 0.85),
        bar(18, 96, 36, 6, muted, 0.6),
        bar(18, 114, 48, 6, muted, 0.6),
        bar(18, 132, 30, 6, muted, 0.45),
        f'<rect x="10" y="164" width="66" height="24" rx="8" fill="{surface}" stroke="{border}" stroke-width="1"/>',
        bar(18, 173, 38, 6, primary, 0.95),
        # cartão principal
        f'<rect x="98" y="42" width="208" height="66" rx="10" fill="{surface}" stroke="{border}" stroke-width="1"/>',
        bar(110, 54, 70, 7, palette["foreground"], 0.9),
        bar(110, 68, 170, 6, line, 0.75),
        bar(110, 80, 140, 6, faint, 0.85),
        # linha de cartões
        f'<rect x="98" y="116" width="100" height="66" rx="10" fill="{surface_alt}" stroke="{border}" stroke-width="1"/>',
        f'<circle cx="116" cy="134" r="8" fill="{info}" opacity="0.9"/>',
        bar(130, 130, 52, 7, palette["foreground"], 0.85),
        bar(110, 152, 72, 6, line, 0.7),
        bar(110, 164, 50, 6, faint, 0.8),
        f'<rect x="206" y="116" width="100" height="66" rx="10" fill="{surface}" stroke="{border}" stroke-width="1"/>',
        # botão primário + indicador + chips de estado
        f'<rect x="216" y="128" width="58" height="22" rx="11" fill="{primary}"/>',
        bar(226, 136, 38, 6, on_primary, 0.95),
        f'<rect x="282" y="129" width="16" height="20" rx="8" fill="{success}" opacity="0.9"/>',
        f'<circle cx="224" cy="164" r="4.5" fill="{warning}"/>',
        f'<circle cx="238" cy="164" r="4.5" fill="{error}"/>',
        f'<circle cx="252" cy="164" r="4.5" fill="{success}"/>',
        bar(264, 161, 34, 6, muted, 0.7),
    ]
    if float(definition.get("translucency", 1.0) or 1.0) < 1.0:
        # brilho de vidro no topo (Liquid Glass)
        parts.append(
            f'<path d="M14 0h292a14 14 0 0 1 14 14v10c-90 10-230 10-320 0V14A14 14 0 0 1 14 0z" '
            f'fill="{palette["foreground"]}" opacity="0.07"/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def preview_for(theme_id: str) -> str:
    """SVG de prévia de um tema do catálogo (para o cartão da interface)."""
    files = _catalog_files()
    if theme_id not in files:
        raise AuthorialThemeError(f"Tema autoral não encontrado: {theme_id!r}")
    path, _is_user = files[theme_id]
    return preview_svg(_load_definition(path))


# ---------------------------------------------------------------------------
# Geração do tema
# ---------------------------------------------------------------------------


def add_gtk3_layer(directory: Path, appearance: str) -> None:
    """Use GTK's complete Adwaita widgets and decorations, including backdrop."""
    layer = directory / "gtk-3.0"
    if layer.exists() or layer.is_symlink():
        return
    layer.mkdir()
    for filename, dark in (("gtk.css", appearance == "dark"), ("gtk-dark.css", True)):
        variant = "gtk-dark.css" if dark else "gtk.css"
        with (layer / filename).open("x", encoding="utf-8") as stream:
            stream.write(f'@import url("resource:///org/gtk/libgtk/theme/Adwaita/{variant}");\n')


def upgrade_gtk3_layer(directory: Path) -> None:
    marker = directory / "vesper-theme.json"
    if directory.is_symlink() or not marker.is_file() or marker.is_symlink():
        return
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return
    if (isinstance(data, dict) and data.get("generator") == "vesper-studio"
            and data.get("name") == directory.name and data.get("appearance") in ("light", "dark")):
        add_gtk3_layer(directory, data["appearance"])


def generate_theme(theme_id: str, install_dir: Path | str | None = None) -> dict:
    """Gera o tema autoral em <install_dir>/<Nome> e devolve metadados."""
    files = _catalog_files()
    if theme_id not in files:
        raise AuthorialThemeError(f"Tema autoral não encontrado: {theme_id!r}")
    path, _is_user = files[theme_id]
    definition = _load_definition(path)
    name = definition["name"]

    shell_css = recolor_shell_css(stock_shell_css(), definition)
    gtk_css = build_libadwaita_css(definition)
    index_theme = (
        "[Desktop Entry]\n"
        "Type=X-GNOME-Metatheme\n"
        f"Name={name}\n"
        f"Comment=Tema autoral Vesper ({definition.get('description', '')[:120]})\n"
        "\n"
        "[X-GNOME-Metatheme]\n"
        f"GtkTheme={name}\n"
    )
    marker = json.dumps(
        {
            "generator": "vesper-studio",
            "id": theme_id,
            "name": name,
            "author": definition.get("author", "Vesper"),
            "appearance": definition.get("appearance", "dark"),
            "palette": definition["theme"],
        },
        ensure_ascii=False,
        indent=2,
    ) + "\n"

    base = Path(install_dir) if install_dir is not None else INSTALL_DIR
    base.mkdir(parents=True, exist_ok=True)
    target = base / name
    staging = Path(tempfile.mkdtemp(prefix=f".{name.replace(' ', '_')}-", dir=base))
    try:
        (staging / "gnome-shell").mkdir()
        (staging / "gnome-shell" / "gnome-shell.css").write_text(shell_css, encoding="utf-8")
        add_gtk3_layer(staging, definition.get("appearance", "dark"))
        (staging / "gtk-4.0").mkdir()
        (staging / "gtk-4.0" / "gtk.css").write_text(gtk_css, encoding="utf-8")
        (staging / "gtk-4.0" / "gtk-dark.css").write_text(gtk_css, encoding="utf-8")
        (staging / "index.theme").write_text(index_theme, encoding="utf-8")
        (staging / "vesper-theme.json").write_text(marker, encoding="utf-8")
        old = None
        if target.is_symlink() or target.is_file():
            raise AuthorialThemeError(f"{target} não é uma pasta do Vesper.")
        if target.exists():
            # Só substitui o que o próprio Vesper gerou.
            if not (target / "vesper-theme.json").is_file():
                raise AuthorialThemeError(
                    f"Já existe um tema “{name}” que não foi criado pelo Vesper; ele foi mantido.")
            old = target.with_name(f".{target.name}.vesper-old-{os.getpid()}-{time.monotonic_ns()}")
            target.rename(old)
        try:
            staging.rename(target)
        except OSError:
            if old is not None:
                old.rename(target)
            raise
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {
        "id": theme_id,
        "name": name,
        "path": str(target),
        "appearance": definition.get("appearance", "dark"),
        "description": definition.get("description", ""),
    }
