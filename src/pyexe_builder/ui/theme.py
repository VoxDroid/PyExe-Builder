from __future__ import annotations

from dataclasses import dataclass

from pyexe_builder.core.resources import icon_path

"""Precision Workbench theme tokens and QSS builder for PyExe-Builder.

Palette architecture:
  - Light ("Drafting Paper"): warm stone canvas (#F6F5F2), crisp paper cards (#FFFFFF),
    hairline dividers (#D6D3CB), high-contrast control borders (#858075), charcoal ink
    (#161614), and deep precision copper accent (#AD4318).
  - Dark ("Graphite Bench"): matte graphite canvas (#141413), elevated slate cards
    (#1C1C1A), hairline dividers (#2E2D2A), accessible control borders (#7A776F),
    off-white ink (#F2F0EA), and forge copper accents (#E67848 text / #B84A1E fill).

All foreground/background pairs maintain WCAG 2.1 AA contrast ratios (>= 4.5:1 text,
>= 3.0:1 interactive control boundaries).
"""


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    name: str
    display_name: str
    canvas: str
    surface: str
    surface_alt: str
    console_bg: str
    border: str
    border_strong: str
    ink: str
    ink_secondary: str
    ink_muted: str
    accent: str
    accent_fill: str
    accent_hover: str
    accent_pressed: str
    accent_tint: str
    accent_ink: str
    success: str
    warning: str
    error: str
    error_ink: str
    logo_bg: str
    logo_border: str
    console_info: str
    console_success: str
    console_warn: str
    console_error: str
    console_debug: str


LIGHT_THEME = ThemeTokens(
    name="light",
    display_name="Drafting Paper",
    canvas="#F6F5F2",
    surface="#FFFFFF",
    surface_alt="#ECEAE4",
    console_bg="#181816",
    border="#D6D3CB",
    border_strong="#858075",
    ink="#161614",
    ink_secondary="#4F4D46",
    ink_muted="#5C5951",
    accent="#AD4318",
    accent_fill="#AD4318",
    accent_hover="#8F3612",
    accent_pressed="#752B0D",
    accent_tint="#FAF1EC",
    accent_ink="#FFFFFF",
    success="#1F6F4A",
    warning="#9A5B13",
    error="#B42318",
    error_ink="#FFFFFF",
    logo_bg="transparent",
    logo_border="transparent",
    console_info="#E6E4DC",
    console_success="#4ADE80",
    console_warn="#FBBF24",
    console_error="#F87171",
    console_debug="#A8A49B",
)

DARK_THEME = ThemeTokens(
    name="dark",
    display_name="Graphite Bench",
    canvas="#141413",
    surface="#1C1C1A",
    surface_alt="#242421",
    console_bg="#10100F",
    border="#2E2D2A",
    border_strong="#7A776F",
    ink="#F2F0EA",
    ink_secondary="#B8B5AB",
    ink_muted="#9C998F",
    accent="#E67848",
    accent_fill="#B84A1E",
    accent_hover="#9C3D17",
    accent_pressed="#7F3112",
    accent_tint="#261812",
    accent_ink="#FFFFFF",
    success="#4ADE80",
    warning="#FBBF24",
    error="#F87171",
    error_ink="#141413",
    logo_bg="#2A2926",
    logo_border="#44423D",
    console_info="#E6E4DC",
    console_success="#4ADE80",
    console_warn="#FBBF24",
    console_error="#F87171",
    console_debug="#9C998F",
)

DEFAULT_THEME = "light"

THEMES: dict[str, ThemeTokens] = {
    "light": LIGHT_THEME,
    "dark": DARK_THEME,
}


def get_theme(name: str) -> ThemeTokens:
    return THEMES.get(name, LIGHT_THEME)


def build_stylesheet(
    theme: ThemeTokens,
    *,
    font_family: str = "JetBrainsMono Nerd Font",
    font_size: int = 12,
    check_icon_url: str | None = None,
) -> str:
    """Compile the complete Qt stylesheet from ThemeTokens and font settings."""
    clamped = max(10, min(16, font_size))
    small = max(10, clamped - 1)
    title_size = clamped + 3
    check_path = check_icon_url if check_icon_url is not None else icon_path("check.png").as_posix()
    check_rule = f'image: url("{check_path}");' if check_path else ""

    return f"""
QWidget {{
    background-color: {theme.canvas};
    color: {theme.ink};
    font-family: "{font_family}", "JetBrains Mono", "Consolas",
        "Noto Sans CJK JP", "Malgun Gothic", "Yu Gothic UI", monospace;
    font-size: {clamped}px;
}}

QMainWindow {{
    background-color: {theme.canvas};
}}

QFrame#TopHeader {{
    background-color: {theme.surface};
    border-bottom: 1px solid {theme.border};
}}

QLabel#HeaderLogo {{
    background-color: {theme.logo_bg};
    border: 1px solid {theme.logo_border};
    border-radius: 6px;
    padding: 2px;
}}

QLabel#AppTitle {{
    background-color: transparent;
    color: {theme.ink};
    font-size: {title_size}px;
    font-weight: 700;
}}

QLabel#AppSubtitle {{
    background-color: transparent;
    color: {theme.ink_muted};
    font-size: {small}px;
}}

QLabel#VersionPill {{
    background-color: {theme.accent_tint};
    color: {theme.accent};
    border: 1px solid {theme.accent};
    border-radius: 4px;
    padding: 2px 8px;
    font-size: {small}px;
    font-weight: 600;
}}

QTabWidget::pane {{
    background-color: {theme.surface};
    border: 1px solid {theme.border};
    border-radius: 6px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: {theme.surface_alt};
    color: {theme.ink_secondary};
    border: 1px solid {theme.border};
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    padding: 6px 9px;
    margin-right: 3px;
    font-weight: 500;
}}

QTabBar::tab:hover {{
    color: {theme.ink};
    background-color: {theme.surface};
}}

QTabBar::tab:selected {{
    background-color: {theme.surface};
    color: {theme.ink};
    border-top: 2px solid {theme.accent};
    font-weight: 600;
}}

QTabBar::tab:focus {{
    border: 2px solid {theme.accent};
}}

QTabBar::tab:disabled {{
    color: {theme.ink_muted};
    background-color: {theme.surface_alt};
}}

QGroupBox {{
    background-color: {theme.surface};
    border: 1px solid {theme.border};
    border-radius: 6px;
    margin-top: 14px;
    padding: 16px 12px 12px 12px;
    font-weight: 600;
    color: {theme.ink};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
    background-color: {theme.surface};
    color: {theme.ink_secondary};
    font-size: {small}px;
}}

QLabel {{
    background-color: transparent;
    color: {theme.ink};
}}

QLabel:disabled {{
    color: {theme.ink_muted};
}}

QLabel#MutedLabel {{
    color: {theme.ink_muted};
    font-size: {small}px;
}}

QLabel#SectionHeading {{
    color: {theme.ink};
    font-weight: 600;
    font-size: {clamped}px;
}}

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{
    background-color: {theme.surface};
    color: {theme.ink};
    border: 1px solid {theme.border_strong};
    border-radius: 5px;
    padding: 6px 9px;
    selection-background-color: {theme.accent_fill};
    selection-color: {theme.accent_ink};
}}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 2px solid {theme.accent};
    padding: 5px 8px;
}}

QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
    background-color: {theme.surface_alt};
    color: {theme.ink_muted};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {theme.surface};
    color: {theme.ink};
    border: 1px solid {theme.border_strong};
    selection-background-color: {theme.accent_tint};
    selection-color: {theme.accent};
}}

QCheckBox {{
    background-color: transparent;
    color: {theme.ink};
    spacing: 8px;
}}

QCheckBox:focus {{
    color: {theme.accent};
}}

QCheckBox:disabled {{
    color: {theme.ink_muted};
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid {theme.border_strong};
    background-color: {theme.surface};
}}

QCheckBox::indicator:checked {{
    background-color: {theme.accent_fill};
    border-color: {theme.accent_fill};
    {check_rule}
}}

QCheckBox::indicator:focus {{
    border: 2px solid {theme.accent};
}}

QCheckBox::indicator:hover {{
    border-color: {theme.accent};
}}

QCheckBox::indicator:disabled {{
    background-color: {theme.surface_alt};
    border-color: {theme.border};
}}

QCheckBox::indicator:checked:disabled {{
    background-color: {theme.border_strong};
    border-color: {theme.border_strong};
}}

QPushButton {{
    background-color: {theme.surface};
    color: {theme.ink};
    border: 1px solid {theme.border_strong};
    border-radius: 5px;
    padding: 7px 12px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {theme.surface_alt};
    border-color: {theme.ink_secondary};
}}

QPushButton:focus {{
    border: 2px solid {theme.accent};
    padding: 6px 11px;
}}

QPushButton:pressed {{
    background-color: {theme.border};
}}

QPushButton:disabled {{
    background-color: {theme.surface_alt};
    color: {theme.ink_muted};
    border-color: {theme.border};
}}

QPushButton#PrimaryButton {{
    background-color: {theme.accent_fill};
    color: {theme.accent_ink};
    border: 1px solid {theme.accent_fill};
    font-weight: 600;
    padding: 8px 16px;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {theme.accent_hover};
    border-color: {theme.accent_hover};
}}

QPushButton#PrimaryButton:focus {{
    border: 2px solid {theme.ink};
    padding: 7px 15px;
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {theme.accent_pressed};
    border-color: {theme.accent_pressed};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {theme.surface_alt};
    border-color: {theme.border};
    color: {theme.ink_muted};
}}

QPushButton#DangerButton {{
    background-color: {theme.surface};
    color: {theme.error};
    border: 1px solid {theme.error};
    font-weight: 600;
    padding: 8px 14px;
}}

QPushButton#DangerButton:hover {{
    background-color: {theme.error};
    color: {theme.error_ink};
}}

QPushButton#DangerButton:focus {{
    border: 2px solid {theme.error};
    padding: 7px 13px;
}}

QPushButton#DangerButton:pressed {{
    background-color: {theme.error};
    color: {theme.error_ink};
}}

QPushButton#DangerButton:disabled {{
    background-color: {theme.surface_alt};
    color: {theme.ink_muted};
    border-color: {theme.border};
}}

QTextEdit#ConsoleOutput, QPlainTextEdit#CommandPreview {{
    background-color: {theme.console_bg};
    color: {theme.console_info};
    border: 1px solid {theme.border_strong};
    border-radius: 6px;
    padding: 8px;
    font-size: {small}px;
}}

QScrollBar:vertical {{
    background: {theme.surface_alt};
    width: 10px;
    margin: 2px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: {theme.border_strong};
    min-height: 24px;
    border-radius: 4px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: {theme.surface_alt};
    height: 10px;
    margin: 2px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal {{
    background: {theme.border_strong};
    min-width: 24px;
    border-radius: 4px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QTextEdit#ConsoleOutput QScrollBar:vertical,
QPlainTextEdit#CommandPreview QScrollBar:vertical {{
    background: {theme.console_bg};
}}

QTextEdit#ConsoleOutput QScrollBar::handle:vertical,
QPlainTextEdit#CommandPreview QScrollBar::handle:vertical {{
    background: {theme.border_strong};
}}

QProgressBar {{
    background-color: {theme.surface_alt};
    border: 1px solid {theme.border_strong};
    border-radius: 4px;
    height: 10px;
}}

QProgressBar::chunk {{
    background-color: {theme.accent};
    border-radius: 3px;
}}

QFrame#FooterBar {{
    background-color: {theme.surface};
    border-top: 1px solid {theme.border};
}}

QFrame#InfoCard {{
    background-color: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 6px;
    padding: 8px;
}}

QSplitter::handle {{
    background-color: {theme.border};
    width: 4px;
}}

QSplitter::handle:hover {{
    background-color: {theme.accent};
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QMenu {{
    background-color: {theme.surface};
    color: {theme.ink};
    border: 1px solid {theme.border_strong};
    padding: 4px;
}}

QMenu::item {{
    padding: 5px 16px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover,
QScrollBar::handle:horizontal:hover {{
    background-color: {theme.ink_muted};
}}

QAbstractScrollArea::corner {{
    background-color: {theme.canvas};
}}

QMenu::item:selected {{
    background-color: {theme.accent_tint};
    color: {theme.accent};
}}

QMenu::item:disabled {{
    color: {theme.ink_muted};
}}

QMenu::separator {{
    height: 1px;
    background-color: {theme.border};
    margin: 4px 8px;
}}

QToolTip {{
    background-color: {theme.console_bg};
    color: {theme.console_info};
    border: 1px solid {theme.border_strong};
    padding: 4px 8px;
    border-radius: 4px;
}}
"""
