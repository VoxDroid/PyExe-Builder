"""Asset path resolution safe for source trees, wheels, and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path

FONT_FILES: tuple[str, ...] = (
    "JetBrainsMonoNerdFont-Regular.ttf",
    "JetBrainsMonoNerdFont-Medium.ttf",
    "JetBrainsMonoNerdFont-SemiBold.ttf",
    "JetBrainsMonoNerdFont-Bold.ttf",
)

ICON_NAMES: tuple[str, ...] = (
    "tab_main",
    "tab_metadata",
    "tab_dependencies",
    "tab_advanced",
    "tab_settings",
    "action_build",
    "action_build_disabled",
    "action_cancel",
    "action_cancel_hover",
    "action_browse",
    "action_copy",
    "action_clear",
    "action_save",
    "action_load",
    "action_folder",
    "action_export",
    "action_reset",
)

_ROOT_ICONS = frozenset({"app_icon.png", "app_icon.ico", "app_icon.svg", "check.png", "check.svg"})


def resource_root() -> Path:
    """Return the package assets directory, respecting PyInstaller _MEIPASS."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "pyexe_builder" / "assets"
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent.parent / "assets"


def asset_path(*parts: str) -> Path:
    """Resolve an asset path relative to the package assets directory."""
    return resource_root().joinpath(*parts)


def icon_path(name: str, variant: str | None = None) -> Path:
    """Resolve a 2D outlined PNG/ICO/SVG icon path for the given theme variant."""
    if name in _ROOT_ICONS:
        return asset_path("icons", name)
    if variant not in ("light", "dark"):
        raise ValueError(f"Unsupported icon variant: {variant!r}")
    filename = name if name.endswith((".png", ".svg")) else f"{name}.png"
    return asset_path("icons", variant, filename)
