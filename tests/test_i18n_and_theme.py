from __future__ import annotations

import re
from pathlib import Path

from pyexe_builder.i18n import SUPPORTED_LANGUAGES, TRANSLATIONS, t
from pyexe_builder.ui.theme import THEMES, build_stylesheet, get_theme

_EMOJI_RE = re.compile(
    "[\U0001f300-\U0001faff\U00002700-\U000027bf\U00002600-\U000026ff]",
    flags=re.UNICODE,
)


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _rel_luminance(fg), _rel_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_all_languages_complete_and_emoji_free() -> None:
    en_keys = set(TRANSLATIONS["en"].keys())
    assert set(SUPPORTED_LANGUAGES.keys()) == set(TRANSLATIONS.keys())
    for lang, table in TRANSLATIONS.items():
        assert set(table.keys()) == en_keys, f"Key mismatch in {lang}"
        for key, value in table.items():
            assert value.strip(), f"Empty string for {lang}.{key}"
            assert not _EMOJI_RE.search(value), f"Emoji found in {lang}.{key}: {value}"


def test_markdown_docs_emoji_free() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    for md_file in repo_root.glob("*.md"):
        content = md_file.read_text(encoding="utf-8")
        assert not _EMOJI_RE.search(content), f"Emoji found in {md_file.name}"


def test_translation_helper_fallback_and_formatting() -> None:
    assert t("en", "app_title") == "PyExe-Builder"
    assert t("unknown_lang", "app_title") == "PyExe-Builder"
    assert t("en", "nonexistent_key_xyz") == "nonexistent_key_xyz"
    formatted = t("en", "confirm_deps_body", count=2, pkgs="a\nb")
    assert "2 package(s)" in formatted
    assert "a\nb" in formatted
    # Missing format placeholder falls back gracefully to raw template
    raw_fallback = t("en", "confirm_deps_body", count=2)
    assert "{pkgs}" in raw_fallback


def test_themes_stylesheet_and_wcag_aa_contrast() -> None:
    assert get_theme("nonexistent").name == "light"
    for name, tokens in THEMES.items():
        assert get_theme(name) is tokens
        qss = build_stylesheet(tokens, font_family="JetBrainsMono Nerd Font", font_size=12)
        assert "JetBrainsMono Nerd Font" in qss
        assert tokens.accent in qss
        assert tokens.accent_fill in qss
        assert tokens.canvas in qss
        assert "QScrollBar" in qss

        # WCAG 2.1 AA text contrast (>= 4.5:1)
        assert _contrast(tokens.ink, tokens.canvas) >= 4.5
        assert _contrast(tokens.ink, tokens.surface) >= 4.5
        assert _contrast(tokens.ink_secondary, tokens.canvas) >= 4.5
        assert _contrast(tokens.ink_secondary, tokens.surface) >= 4.5
        assert _contrast(tokens.ink_muted, tokens.canvas) >= 4.5
        assert _contrast(tokens.ink_muted, tokens.surface) >= 4.5
        assert _contrast(tokens.ink_muted, tokens.surface_alt) >= 4.5
        assert _contrast(tokens.accent_ink, tokens.accent_fill) >= 4.5
        assert _contrast(tokens.accent_ink, tokens.accent_hover) >= 4.5
        assert _contrast(tokens.accent_ink, tokens.accent_pressed) >= 4.5
        assert _contrast(tokens.accent, tokens.accent_tint) >= 4.5
        assert _contrast(tokens.accent, tokens.canvas) >= 4.5
        assert _contrast(tokens.accent, tokens.surface) >= 4.5
        assert _contrast(tokens.accent, tokens.surface_alt) >= 4.5
        assert _contrast(tokens.error_ink, tokens.error) >= 4.5

        # Console palette on console_bg (>= 4.5:1)
        assert _contrast(tokens.console_info, tokens.console_bg) >= 4.5
        assert _contrast(tokens.console_success, tokens.console_bg) >= 4.5
        assert _contrast(tokens.console_warn, tokens.console_bg) >= 4.5
        assert _contrast(tokens.console_error, tokens.console_bg) >= 4.5
        assert _contrast(tokens.console_debug, tokens.console_bg) >= 4.5

        # WCAG 2.1 SC 1.4.11 non-text control border contrast (>= 3.0:1)
        assert _contrast(tokens.border_strong, tokens.surface) >= 3.0
        assert _contrast(tokens.border_strong, tokens.canvas) >= 3.0

    # Clamping bounds
    assert "font-size: 10px;" in build_stylesheet(THEMES["light"], font_size=4)
    assert "font-size: 16px;" in build_stylesheet(THEMES["dark"], font_size=30)


def test_all_languages_placeholder_parity() -> None:
    import string

    en_map = TRANSLATIONS["en"]
    for lang, mapping in TRANSLATIONS.items():
        for key, val in mapping.items():
            en_fields = {
                f for _, f, _, _ in string.Formatter().parse(en_map[key]) if f is not None
            }
            val_fields = {f for _, f, _, _ in string.Formatter().parse(val) if f is not None}
            assert val_fields == en_fields, f"Placeholder mismatch in {lang}.{key}"
