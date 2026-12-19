# ruff: noqa: E501
"""Generate crisp 2D outlined SVG, PNG, and ICO icons for PyExe-Builder."""

from __future__ import annotations

from pathlib import Path

import cairosvg
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
ICONS_ROOT = REPO_ROOT / "src" / "pyexe_builder" / "assets" / "icons"
DOCS_ASSETS = REPO_ROOT / "docs" / "assets"

LIGHT_STROKE = "#161614"
LIGHT_ACCENT = "#AD4318"
LIGHT_MUTED = "#5C5951"
LIGHT_ERROR = "#B42318"
LIGHT_ERROR_INK = "#FFFFFF"

DARK_STROKE = "#F2F0EA"
DARK_ACCENT = "#E67848"
DARK_MUTED = "#9C998F"
DARK_ERROR = "#F87171"
DARK_ERROR_INK = "#141413"

ON_ACCENT_STROKE = "#FFFFFF"


def build_app_icon_svg() -> str:
    """Return a clean 2D outlined drafting-workbench vector emblem (512x512)."""
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <!-- Base 2D drafting card with bold architectural outline -->
  <rect x="28" y="28" width="456" height="456" rx="92" fill="#F6F5F2" stroke="#161614" stroke-width="22"/>
  <!-- Inner hairline drafting frame -->
  <rect x="60" y="60" width="392" height="392" rx="64" fill="none" stroke="#D6D3CB" stroke-width="6"/>
  <!-- Corner registration ticks -->
  <path d="M96 96 h20 M96 96 v20 M416 96 h-20 M416 96 v20 M96 416 h20 M96 416 v-20 M416 416 h-20 M416 416 v-20"
        fill="none" stroke="#858075" stroke-width="6" stroke-linecap="round"/>

  <!-- 2D Outlined Executable Window Frame -->
  <rect x="116" y="128" width="280" height="240" rx="28" fill="#FFFFFF" stroke="#161614" stroke-width="18" stroke-linejoin="round"/>
  <!-- Window titlebar divider -->
  <line x1="116" y1="188" x2="396" y2="188" stroke="#161614" stroke-width="14"/>
  <!-- Outlined window control dots -->
  <circle cx="154" cy="158" r="10" fill="#AD4318" stroke="#161614" stroke-width="6"/>
  <circle cx="188" cy="158" r="10" fill="#F6F5F2" stroke="#161614" stroke-width="6"/>
  <circle cx="222" cy="158" r="10" fill="#F6F5F2" stroke="#161614" stroke-width="6"/>

  <!-- Code prompt chevron (2D outlined copper accent) -->
  <polyline points="164,234 214,274 164,314" fill="none" stroke="#AD4318" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>
  <!-- Output package / executable block (2D outlined) -->
  <rect x="242" y="232" width="110" height="84" rx="14" fill="#FAF1EC" stroke="#161614" stroke-width="16" stroke-linejoin="round"/>
  <!-- Package seal cross-lines -->
  <line x1="297" y1="232" x2="297" y2="316" stroke="#AD4318" stroke-width="12"/>
  <line x1="242" y1="274" x2="352" y2="274" stroke="#161614" stroke-width="12"/>
  <!-- Small center node -->
  <circle cx="297" cy="274" r="11" fill="#FFFFFF" stroke="#161614" stroke-width="8"/>

  <!-- Bottom build baseline indicator -->
  <line x1="156" y1="400" x2="276" y2="400" stroke="#161614" stroke-width="14" stroke-linecap="round"/>
  <line x1="306" y1="400" x2="356" y2="400" stroke="#AD4318" stroke-width="14" stroke-linecap="round"/>
</svg>
"""


def _svg_wrap(body: str, stroke_width: str = "1.9") -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" '
        f'fill="none" stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round">\n'
        f"{body}\n"
        "</svg>\n"
    )


def build_check_svg() -> str:
    """Return a crisp 2D outlined white checkmark SVG for checked checkboxes."""
    return _svg_wrap(
        '  <polyline points="5.5,12.5 10,17 18.5,7.5" stroke="#FFFFFF"/>',
        stroke_width="2.6",
    )


def get_in_app_icon_svgs(
    stroke: str,
    accent: str,
    muted: str,
    error: str,
    error_ink: str,
) -> dict[str, str]:
    """Return 2D outlined 24x24 SVG definitions for all in-app icons."""
    return {
        "tab_main": _svg_wrap(
            f'  <rect x="3" y="4" width="18" height="16" rx="2.5" stroke="{stroke}"/>\n'
            f'  <line x1="3" y1="9" x2="21" y2="9" stroke="{stroke}"/>\n'
            f'  <polyline points="8,13 11,15.5 8,18" stroke="{accent}"/>\n'
            f'  <line x1="13" y1="17.5" x2="17" y2="17.5" stroke="{stroke}"/>'
        ),
        "tab_metadata": _svg_wrap(
            f'  <path d="M4 7a2 2 0 0 1 2-2h7l7 7-7 7-7-7V7z" stroke="{stroke}"/>\n'
            f'  <circle cx="9.5" cy="9.5" r="1.5" stroke="{accent}"/>\n'
            f'  <line x1="12.5" y1="12.5" x2="15.5" y2="15.5" stroke="{stroke}"/>'
        ),
        "tab_dependencies": _svg_wrap(
            f'  <polygon points="12,3 20,7.5 12,12 4,7.5" stroke="{accent}"/>\n'
            f'  <polyline points="4,12 12,16.5 20,12" stroke="{stroke}"/>\n'
            f'  <polyline points="4,16.5 12,21 20,16.5" stroke="{stroke}"/>'
        ),
        "tab_advanced": _svg_wrap(
            f'  <line x1="4" y1="6" x2="6.8" y2="6" stroke="{stroke}"/>\n'
            f'  <line x1="11.2" y1="6" x2="20" y2="6" stroke="{stroke}"/>\n'
            f'  <circle cx="9" cy="6" r="2.2" fill="none" stroke="{accent}"/>\n'
            f'  <line x1="4" y1="12" x2="12.8" y2="12" stroke="{stroke}"/>\n'
            f'  <line x1="17.2" y1="12" x2="20" y2="12" stroke="{stroke}"/>\n'
            f'  <circle cx="15" cy="12" r="2.2" fill="none" stroke="{accent}"/>\n'
            f'  <line x1="4" y1="18" x2="8.8" y2="18" stroke="{stroke}"/>\n'
            f'  <line x1="13.2" y1="18" x2="20" y2="18" stroke="{stroke}"/>\n'
            f'  <circle cx="11" cy="18" r="2.2" fill="none" stroke="{accent}"/>'
        ),
        "tab_settings": _svg_wrap(
            f'  <circle cx="12" cy="12" r="3.2" stroke="{accent}"/>\n'
            f'  <path d="M12 3v2.2 M12 18.8V21 M3 12h2.2 M18.8 12H21 '
            f'M5.6 5.6l1.6 1.6 M16.8 16.8l1.6 1.6 M18.4 5.6l-1.6 1.6 M7.2 16.8l-1.6 1.6" stroke="{stroke}"/>\n'
            f'  <circle cx="12" cy="12" r="6.8" stroke="{stroke}"/>'
        ),
        "action_build": _svg_wrap(
            f'  <polygon points="6,4.5 19.5,12 6,19.5" stroke="{ON_ACCENT_STROKE}"/>'
        ),
        "action_build_disabled": _svg_wrap(
            f'  <polygon points="6,4.5 19.5,12 6,19.5" stroke="{muted}"/>'
        ),
        "action_cancel": _svg_wrap(
            f'  <circle cx="12" cy="12" r="9" stroke="{error}"/>\n'
            f'  <line x1="9" y1="9" x2="15" y2="15" stroke="{error}"/>\n'
            f'  <line x1="15" y1="9" x2="9" y2="15" stroke="{error}"/>'
        ),
        "action_cancel_hover": _svg_wrap(
            f'  <circle cx="12" cy="12" r="9" stroke="{error_ink}"/>\n'
            f'  <line x1="9" y1="9" x2="15" y2="15" stroke="{error_ink}"/>\n'
            f'  <line x1="15" y1="9" x2="9" y2="15" stroke="{error_ink}"/>'
        ),
        "action_browse": _svg_wrap(
            f'  <path d="M3 7a2 2 0 0 1 2-2h4.5l2 2H19a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" stroke="{stroke}"/>\n'
            f'  <line x1="3" y1="10.5" x2="21" y2="10.5" stroke="{accent}"/>'
        ),
        "action_copy": _svg_wrap(
            f'  <rect x="9.5" y="9" width="10.5" height="11" rx="2" stroke="{stroke}"/>\n'
            f'  <path d="M6 15H5a1.5 1.5 0 0 1-1.5-1.5V4.5A1.5 1.5 0 0 1 5 3h8.5A1.5 1.5 0 0 1 15 4.5V6" stroke="{accent}"/>'
        ),
        "action_clear": _svg_wrap(
            f'  <polyline points="4,7 20,7" stroke="{stroke}"/>\n'
            f'  <path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" stroke="{accent}"/>\n'
            f'  <path d="M6.5 7l1 12.5a1.5 1.5 0 0 0 1.5 1.5h6a1.5 1.5 0 0 0 1.5-1.5L17.5 7" stroke="{stroke}"/>\n'
            f'  <line x1="10" y1="11" x2="10" y2="17" stroke="{stroke}"/>\n'
            f'  <line x1="14" y1="11" x2="14" y2="17" stroke="{stroke}"/>'
        ),
        "action_save": _svg_wrap(
            f'  <path d="M5 4h11l3 3v12a1.5 1.5 0 0 1-1.5 1.5h-12A1.5 1.5 0 0 1 4 19V5.5A1.5 1.5 0 0 1 5 4z" stroke="{stroke}"/>\n'
            f'  <rect x="8" y="4" width="7" height="5" stroke="{accent}"/>\n'
            f'  <rect x="7.5" y="13.5" width="9" height="7" stroke="{stroke}"/>'
        ),
        "action_load": _svg_wrap(
            f'  <path d="M4 15v4a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-4" stroke="{stroke}"/>\n'
            f'  <polyline points="8,9 12,5 16,9" stroke="{accent}"/>\n'
            f'  <line x1="12" y1="5" x2="12" y2="15" stroke="{accent}"/>'
        ),
        "action_folder": _svg_wrap(
            f'  <path d="M3 6.5a2 2 0 0 1 2-2h4.2l2 2H19a2 2 0 0 1 2 2v3" stroke="{stroke}"/>\n'
            f'  <path d="M3 9.5v7a2 2 0 0 0 2 2h7" stroke="{stroke}"/>\n'
            f'  <polyline points="15,14 20,14 20,19" stroke="{accent}"/>\n'
            f'  <line x1="14" y1="20" x2="20" y2="14" stroke="{accent}"/>'
        ),
        "action_export": _svg_wrap(
            f'  <path d="M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8z" stroke="{stroke}"/>\n'
            f'  <polyline points="14,3 14,8 19,8" stroke="{stroke}"/>\n'
            f'  <polyline points="9,14 12,17 15,14" stroke="{accent}"/>\n'
            f'  <line x1="12" y1="11" x2="12" y2="17" stroke="{accent}"/>'
        ),
        "action_reset": _svg_wrap(
            f'  <polyline points="4,5 4,10 9,10" stroke="{accent}"/>\n'
            f'  <path d="M5.5 10a7.5 7.5 0 1 1 1.4 8.2" stroke="{stroke}"/>'
        ),
    }


def render_svg_to_png(svg_text: str, out_path: Path, size: int) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cairosvg.svg2png(
        bytestring=svg_text.encode("utf-8"),
        write_to=str(out_path),
        output_width=size,
        output_height=size,
    )


def main() -> None:
    ICONS_ROOT.mkdir(parents=True, exist_ok=True)
    DOCS_ASSETS.mkdir(parents=True, exist_ok=True)

    # 1. Main App Icon (SVG, 512px PNG, multi-size ICO, and docs assets)
    app_svg = build_app_icon_svg()
    (ICONS_ROOT / "app_icon.svg").write_text(app_svg, encoding="utf-8")
    app_png = ICONS_ROOT / "app_icon.png"
    render_svg_to_png(app_svg, app_png, 512)
    render_svg_to_png(app_svg, DOCS_ASSETS / "app_icon.png", 512)
    (DOCS_ASSETS / "app_icon.svg").write_text(app_svg, encoding="utf-8")

    with Image.open(app_png) as img:
        img.save(
            ICONS_ROOT / "app_icon.ico",
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )

    # 2. Checkbox Checkmark (2D outlined white check)
    check_svg = build_check_svg()
    (ICONS_ROOT / "check.svg").write_text(check_svg, encoding="utf-8")
    render_svg_to_png(check_svg, ICONS_ROOT / "check.png", 16)

    # 3. In-App Icons (Light & Dark 2D outlined sets at 32x32 2x HiDPI PNG + SVG)
    for variant, stroke, accent, muted, error, error_ink in (
        ("light", LIGHT_STROKE, LIGHT_ACCENT, LIGHT_MUTED, LIGHT_ERROR, LIGHT_ERROR_INK),
        ("dark", DARK_STROKE, DARK_ACCENT, DARK_MUTED, DARK_ERROR, DARK_ERROR_INK),
    ):
        variant_dir = ICONS_ROOT / variant
        variant_dir.mkdir(parents=True, exist_ok=True)
        icons = get_in_app_icon_svgs(stroke, accent, muted, error, error_ink)
        for name, svg_text in icons.items():
            (variant_dir / f"{name}.svg").write_text(svg_text, encoding="utf-8")
            render_svg_to_png(svg_text, variant_dir / f"{name}.png", 32)

    print("Rendered 2D outlined app icon, checkbox check, and all light/dark in-app icons.")


if __name__ == "__main__":
    main()
