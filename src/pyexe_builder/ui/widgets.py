from __future__ import annotations

import html
import platform
import sys
from collections.abc import Callable
from datetime import datetime

import psutil
from PyQt6.QtCore import QSignalBlocker, QSize
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pyexe_builder.core.models import DebugMode
from pyexe_builder.i18n import SUPPORTED_LANGUAGES, t
from pyexe_builder.ui.theme import ThemeTokens


class ConsoleOutput(QTextEdit):
    """Read-only, HTML-escaped monospace build console."""

    def __init__(self, theme: ThemeTokens, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ConsoleOutput")
        self.setReadOnly(True)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self._theme = theme

    def set_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme

    def append_message(self, message: str, level: str = "INFO") -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        normalized = level.upper()
        palette = {
            "INFO": self._theme.console_info,
            "WARNING": self._theme.console_warn,
            "ERROR": self._theme.console_error,
            "DEBUG": self._theme.console_debug,
            "SUCCESS": self._theme.console_success,
        }
        color = palette.get(normalized, self._theme.console_info)
        escaped_msg = html.escape(message)
        escaped_lvl = html.escape(normalized)
        line_html = (
            f'<span style="color:{self._theme.console_debug};">[{timestamp}]</span> '
            f'<span style="color:{color}; font-weight:600;">{escaped_lvl}</span> '
            f'<span style="color:{color};">{escaped_msg}</span>'
        )
        self.append(line_html)
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)


class SystemInfoPanel(QFrame):
    """Compact diagnostic card displaying cached host OS, Python, arch, and RAM."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("InfoCard")
        layout = QGridLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setHorizontalSpacing(16)
        layout.setVerticalSpacing(4)

        self._os_val = f"{platform.system()} {platform.release()}"
        self._py_val = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        self._arch_raw = platform.machine()
        self._ram_val = f"{psutil.virtual_memory().total / (1024**3):.1f} GB"

        self.os_label = QLabel()
        self.py_label = QLabel()
        self.arch_label = QLabel()
        self.ram_label = QLabel()

        for lbl in (self.os_label, self.py_label, self.arch_label, self.ram_label):
            lbl.setObjectName("MutedLabel")

        layout.addWidget(self.os_label, 0, 0)
        layout.addWidget(self.py_label, 0, 1)
        layout.addWidget(self.arch_label, 1, 0)
        layout.addWidget(self.ram_label, 1, 1)

        self.retranslate("en")

    def retranslate(self, lang: str) -> None:
        arch_val = self._arch_raw or t(lang, "sys_unknown")
        self.os_label.setText(f"{t(lang, 'sys_os')}: {self._os_val}")
        self.py_label.setText(f"{t(lang, 'sys_python')}: {self._py_val}")
        self.arch_label.setText(f"{t(lang, 'sys_arch')}: {arch_val}")
        self.ram_label.setText(f"{t(lang, 'sys_memory')}: {self._ram_val}")


class MetadataTab(QWidget):
    """Windows VSVersionInfo metadata configuration tab."""

    def __init__(
        self,
        on_change: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 16, 14, 14)
        outer.setSpacing(12)

        self.group = QGroupBox()
        form = QFormLayout(self.group)
        form.setSpacing(10)

        self.version_edit = QLineEdit("1.0.0.0")
        self.company_edit = QLineEdit()
        self.product_name_edit = QLineEdit()
        self.description_edit = QLineEdit()
        self.copyright_edit = QLineEdit()
        self.trademark_edit = QLineEdit()

        self.version_label = QLabel()
        self.company_label = QLabel()
        self.product_name_label = QLabel()
        self.description_label = QLabel()
        self.copyright_label = QLabel()
        self.trademark_label = QLabel()
        self.note_label = QLabel()
        self.note_label.setObjectName("MutedLabel")
        self.note_label.setWordWrap(True)

        self.version_label.setBuddy(self.version_edit)
        self.company_label.setBuddy(self.company_edit)
        self.product_name_label.setBuddy(self.product_name_edit)
        self.description_label.setBuddy(self.description_edit)
        self.copyright_label.setBuddy(self.copyright_edit)
        self.trademark_label.setBuddy(self.trademark_edit)

        form.addRow(self.version_label, self.version_edit)
        form.addRow(self.company_label, self.company_edit)
        form.addRow(self.product_name_label, self.product_name_edit)
        form.addRow(self.description_label, self.description_edit)
        form.addRow(self.copyright_label, self.copyright_edit)
        form.addRow(self.trademark_label, self.trademark_edit)
        form.addRow(self.note_label)

        outer.addWidget(self.group)
        outer.addStretch(1)

        if on_change is not None:
            for field in (
                self.version_edit,
                self.company_edit,
                self.product_name_edit,
                self.description_edit,
                self.copyright_edit,
                self.trademark_edit,
            ):
                field.textChanged.connect(on_change)

    def retranslate(self, lang: str) -> None:
        self.group.setTitle(t(lang, "meta_group"))
        self.version_label.setText(t(lang, "version_label"))
        self.company_label.setText(t(lang, "company_label"))
        self.product_name_label.setText(t(lang, "product_name_label"))
        self.description_label.setText(t(lang, "description_label"))
        self.copyright_label.setText(t(lang, "copyright_label"))
        self.trademark_label.setText(t(lang, "trademark_label"))
        self.note_label.setText(t(lang, "meta_note"))

        self.version_edit.setAccessibleName(t(lang, "version_label"))
        self.company_edit.setAccessibleName(t(lang, "company_label"))
        self.product_name_edit.setAccessibleName(t(lang, "product_name_label"))
        self.description_edit.setAccessibleName(t(lang, "description_label"))
        self.copyright_edit.setAccessibleName(t(lang, "copyright_label"))
        self.trademark_edit.setAccessibleName(t(lang, "trademark_label"))


class DependenciesTab(QWidget):
    """Hidden imports, collect-all, excludes, data files, binaries, and requirements.txt tab."""

    def __init__(
        self,
        on_change: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 16, 14, 14)
        outer.setSpacing(12)

        self.group = QGroupBox()
        layout = QVBoxLayout(self.group)
        layout.setSpacing(6)

        self.hidden_label = QLabel()
        self.hidden_edit = QPlainTextEdit()
        self.hidden_edit.setPlaceholderText("sqlite3\npkg.submodule")
        self.hidden_edit.setMinimumHeight(44)
        self.hidden_edit.setMaximumHeight(58)

        self.collect_all_label = QLabel()
        self.collect_all_edit = QPlainTextEdit()
        self.collect_all_edit.setPlaceholderText("certifi\nrich")
        self.collect_all_edit.setMinimumHeight(44)
        self.collect_all_edit.setMaximumHeight(54)

        self.exclude_label = QLabel()
        self.exclude_edit = QPlainTextEdit()
        self.exclude_edit.setPlaceholderText("tkinter\nunittest")
        self.exclude_edit.setMinimumHeight(44)
        self.exclude_edit.setMaximumHeight(54)

        self.data_label = QLabel()
        self.data_edit = QPlainTextEdit()
        self.data_edit.setPlaceholderText("assets/config.json:assets")
        self.data_edit.setMinimumHeight(44)
        self.data_edit.setMaximumHeight(58)

        self.binaries_label = QLabel()
        self.binaries_edit = QPlainTextEdit()
        self.binaries_edit.setPlaceholderText("libs/helper.dll:libs")
        self.binaries_edit.setMinimumHeight(44)
        self.binaries_edit.setMaximumHeight(54)

        for lbl, edit in (
            (self.hidden_label, self.hidden_edit),
            (self.collect_all_label, self.collect_all_edit),
            (self.exclude_label, self.exclude_edit),
            (self.data_label, self.data_edit),
            (self.binaries_label, self.binaries_edit),
        ):
            lbl.setWordWrap(True)
            lbl.setBuddy(edit)

        self.auto_deps_check = QCheckBox()

        layout.addWidget(self.hidden_label)
        layout.addWidget(self.hidden_edit)
        layout.addWidget(self.collect_all_label)
        layout.addWidget(self.collect_all_edit)
        layout.addWidget(self.exclude_label)
        layout.addWidget(self.exclude_edit)
        layout.addWidget(self.data_label)
        layout.addWidget(self.data_edit)
        layout.addWidget(self.binaries_label)
        layout.addWidget(self.binaries_edit)
        layout.addWidget(self.auto_deps_check)

        outer.addWidget(self.group)
        outer.addStretch(1)

        if on_change is not None:
            self.hidden_edit.textChanged.connect(on_change)
            self.collect_all_edit.textChanged.connect(on_change)
            self.exclude_edit.textChanged.connect(on_change)
            self.data_edit.textChanged.connect(on_change)
            self.binaries_edit.textChanged.connect(on_change)
            self.auto_deps_check.stateChanged.connect(on_change)

    def retranslate(self, lang: str) -> None:
        self.group.setTitle(t(lang, "deps_group"))
        self.hidden_label.setText(t(lang, "hidden_imports_label"))
        self.collect_all_label.setText(t(lang, "collect_all_label"))
        self.exclude_label.setText(t(lang, "exclude_modules_label"))
        self.data_label.setText(t(lang, "data_files_label"))
        self.binaries_label.setText(t(lang, "binaries_label"))
        self.auto_deps_check.setText(t(lang, "auto_deps"))

        self.hidden_edit.setAccessibleName(t(lang, "hidden_imports_label"))
        self.collect_all_edit.setAccessibleName(t(lang, "collect_all_label"))
        self.exclude_edit.setAccessibleName(t(lang, "exclude_modules_label"))
        self.data_edit.setAccessibleName(t(lang, "data_files_label"))
        self.binaries_edit.setAccessibleName(t(lang, "binaries_label"))


class AdvancedTab(QWidget):
    """Diagnostics, work dir, splash screen, runtime hooks, symbol stripping, and UPX options."""

    def __init__(
        self,
        on_browse_upx: Callable[[], None] | None = None,
        on_browse_work: Callable[[], None] | None = None,
        on_browse_splash: Callable[[], None] | None = None,
        on_change: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 16, 14, 14)
        outer.setSpacing(12)

        self.group = QGroupBox()
        form = QFormLayout(self.group)
        form.setSpacing(10)

        self.debug_label = QLabel()
        self.debug_combo = QComboBox()
        for mode in DebugMode:
            self.debug_combo.addItem(mode.value, mode)
        self.debug_label.setBuddy(self.debug_combo)

        self.work_label = QLabel()
        work_row = QHBoxLayout()
        self.work_edit = QLineEdit()
        self.work_browse_btn = QPushButton()
        self.work_browse_btn.setIconSize(QSize(15, 15))
        self.work_label.setBuddy(self.work_edit)
        work_row.addWidget(self.work_edit, 1)
        work_row.addWidget(self.work_browse_btn)

        self.splash_label = QLabel()
        splash_row = QHBoxLayout()
        self.splash_edit = QLineEdit()
        self.splash_browse_btn = QPushButton()
        self.splash_browse_btn.setIconSize(QSize(15, 15))
        self.splash_label.setBuddy(self.splash_edit)
        splash_row.addWidget(self.splash_edit, 1)
        splash_row.addWidget(self.splash_browse_btn)

        self.runtime_hooks_label = QLabel()
        self.runtime_hooks_label.setWordWrap(True)
        self.runtime_hooks_edit = QPlainTextEdit()
        self.runtime_hooks_edit.setPlaceholderText("hooks/set_env.py")
        self.runtime_hooks_edit.setMinimumHeight(44)
        self.runtime_hooks_edit.setMaximumHeight(58)
        self.runtime_hooks_label.setBuddy(self.runtime_hooks_edit)

        self.strip_check = QCheckBox()
        self.no_upx_check = QCheckBox()
        self.no_upx_check.setChecked(True)

        self.upx_label = QLabel()
        upx_row = QHBoxLayout()
        self.upx_edit = QLineEdit()
        self.upx_browse_btn = QPushButton()
        self.upx_browse_btn.setIconSize(QSize(15, 15))
        self.upx_label.setBuddy(self.upx_edit)
        upx_row.addWidget(self.upx_edit, 1)
        upx_row.addWidget(self.upx_browse_btn)

        self.disable_tb_check = QCheckBox()

        form.addRow(self.debug_label, self.debug_combo)
        form.addRow(self.work_label, work_row)
        form.addRow(self.splash_label, splash_row)
        form.addRow(self.runtime_hooks_label, self.runtime_hooks_edit)
        form.addRow(self.strip_check)
        form.addRow(self.no_upx_check)
        form.addRow(self.upx_label, upx_row)
        form.addRow(self.disable_tb_check)

        outer.addWidget(self.group)
        outer.addStretch(1)

        if on_browse_upx is not None:
            self.upx_browse_btn.clicked.connect(on_browse_upx)
        if on_browse_work is not None:
            self.work_browse_btn.clicked.connect(on_browse_work)
        if on_browse_splash is not None:
            self.splash_browse_btn.clicked.connect(on_browse_splash)
        if on_change is not None:
            self.debug_combo.currentIndexChanged.connect(on_change)
            self.work_edit.textChanged.connect(on_change)
            self.splash_edit.textChanged.connect(on_change)
            self.runtime_hooks_edit.textChanged.connect(on_change)
            self.strip_check.stateChanged.connect(on_change)
            self.no_upx_check.stateChanged.connect(on_change)
            self.upx_edit.textChanged.connect(on_change)
            self.disable_tb_check.stateChanged.connect(on_change)

        self.no_upx_check.toggled.connect(self._sync_upx_enabled)
        self._sync_upx_enabled(self.no_upx_check.isChecked())

    def _sync_upx_enabled(self, disabled: bool) -> None:
        self.upx_edit.setEnabled(not disabled)
        self.upx_browse_btn.setEnabled(not disabled)

    def current_debug_mode(self) -> DebugMode:
        data = self.debug_combo.currentData()
        return data if isinstance(data, DebugMode) else DebugMode.NONE

    def set_debug_mode(self, mode: DebugMode) -> None:
        with QSignalBlocker(self.debug_combo):
            idx = self.debug_combo.findData(mode)
            if idx >= 0:
                self.debug_combo.setCurrentIndex(idx)

    def retranslate(self, lang: str) -> None:
        browse_text = t(lang, "browse")
        self.group.setTitle(t(lang, "adv_group"))
        self.debug_label.setText(t(lang, "debug_mode"))
        self.work_label.setText(t(lang, "work_dir_label"))
        self.work_edit.setPlaceholderText(t(lang, "work_dir_placeholder"))
        self.work_browse_btn.setText(browse_text)
        self.work_browse_btn.setAccessibleName(f"{browse_text}: {t(lang, 'work_dir_label')}")
        self.splash_label.setText(t(lang, "splash_label"))
        self.splash_edit.setPlaceholderText(t(lang, "splash_placeholder"))
        self.splash_browse_btn.setText(browse_text)
        self.splash_browse_btn.setAccessibleName(f"{browse_text}: {t(lang, 'splash_label')}")
        self.runtime_hooks_label.setText(t(lang, "runtime_hooks_label"))
        self.strip_check.setText(t(lang, "strip_symbols"))
        self.no_upx_check.setText(t(lang, "no_upx"))
        self.upx_label.setText(t(lang, "upx_dir_label"))
        self.upx_edit.setPlaceholderText(t(lang, "upx_dir_placeholder"))
        self.upx_browse_btn.setText(browse_text)
        self.upx_browse_btn.setAccessibleName(f"{browse_text}: {t(lang, 'upx_dir_label')}")
        self.disable_tb_check.setText(t(lang, "disable_tb"))

        self.debug_combo.setAccessibleName(t(lang, "debug_mode"))
        self.work_edit.setAccessibleName(t(lang, "work_dir_label"))
        self.splash_edit.setAccessibleName(t(lang, "splash_label"))
        self.runtime_hooks_edit.setAccessibleName(t(lang, "runtime_hooks_label"))
        self.upx_edit.setAccessibleName(t(lang, "upx_dir_label"))


class SettingsTab(QWidget):
    """Theme, language, font size, animation preferences, and host environment info."""

    def __init__(
        self,
        on_settings_changed: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 16, 14, 14)
        outer.setSpacing(12)

        self.group = QGroupBox()
        form = QFormLayout(self.group)
        form.setSpacing(10)

        self.theme_label = QLabel()
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("", "light")
        self.theme_combo.addItem("", "dark")
        self.theme_label.setBuddy(self.theme_combo)

        self.lang_label = QLabel()
        self.lang_combo = QComboBox()
        for code, label in SUPPORTED_LANGUAGES.items():
            self.lang_combo.addItem(label, code)
        self.lang_label.setBuddy(self.lang_combo)

        self.font_label = QLabel()
        self.font_spin = QSpinBox()
        self.font_spin.setRange(10, 16)
        self.font_spin.setValue(12)
        self.font_spin.setSuffix(" px")
        self.font_label.setBuddy(self.font_spin)

        self.anim_check = QCheckBox()
        self.anim_check.setChecked(True)

        form.addRow(self.theme_label, self.theme_combo)
        form.addRow(self.lang_label, self.lang_combo)
        form.addRow(self.font_label, self.font_spin)
        form.addRow(self.anim_check)

        self.sys_group = QGroupBox()
        sys_layout = QVBoxLayout(self.sys_group)
        self.sys_panel = SystemInfoPanel()
        sys_layout.addWidget(self.sys_panel)

        outer.addWidget(self.group)
        outer.addWidget(self.sys_group)
        outer.addStretch(1)

        if on_settings_changed is not None:
            self.theme_combo.currentIndexChanged.connect(on_settings_changed)
            self.lang_combo.currentIndexChanged.connect(on_settings_changed)
            self.font_spin.valueChanged.connect(on_settings_changed)
            self.anim_check.stateChanged.connect(on_settings_changed)

    def current_theme_name(self) -> str:
        val = self.theme_combo.currentData()
        return str(val) if val else "light"

    def current_lang_code(self) -> str:
        val = self.lang_combo.currentData()
        return str(val) if val else "en"

    def set_theme_name(self, theme_name: str) -> None:
        with QSignalBlocker(self.theme_combo):
            idx = self.theme_combo.findData(theme_name)
            if idx >= 0:
                self.theme_combo.setCurrentIndex(idx)

    def set_lang_code(self, lang_code: str) -> None:
        with QSignalBlocker(self.lang_combo):
            idx = self.lang_combo.findData(lang_code)
            if idx >= 0:
                self.lang_combo.setCurrentIndex(idx)

    def set_font_size(self, size: int) -> None:
        with QSignalBlocker(self.font_spin):
            self.font_spin.setValue(max(10, min(16, size)))

    def set_animations_enabled(self, enabled: bool) -> None:
        with QSignalBlocker(self.anim_check):
            self.anim_check.setChecked(enabled)

    def retranslate(self, lang: str) -> None:
        self.group.setTitle(t(lang, "settings_group"))
        self.theme_label.setText(t(lang, "theme_label"))
        with QSignalBlocker(self.theme_combo):
            self.theme_combo.setItemText(0, t(lang, "theme_light"))
            self.theme_combo.setItemText(1, t(lang, "theme_dark"))
        self.lang_label.setText(t(lang, "language_label"))
        self.font_label.setText(t(lang, "font_size_label"))
        self.anim_check.setText(t(lang, "animations_label"))
        self.sys_group.setTitle(t(lang, "sys_info_group"))
        self.sys_panel.retranslate(lang)

        self.theme_combo.setAccessibleName(t(lang, "theme_label"))
        self.lang_combo.setAccessibleName(t(lang, "language_label"))
        self.font_spin.setAccessibleName(t(lang, "font_size_label"))
