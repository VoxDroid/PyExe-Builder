from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QSettings,
    QSize,
    Qt,
    QThread,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QCloseEvent, QFont, QFontDatabase, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pyexe_builder import __version__
from pyexe_builder.core.command import build_pyinstaller_command, format_command_preview
from pyexe_builder.core.models import BuildConfig, BuildResult, BuildStatus, VersionMetadata
from pyexe_builder.core.resources import FONT_FILES, asset_path, icon_path
from pyexe_builder.core.runner import SubprocessBuildRunner, install_requirements_subprocess
from pyexe_builder.core.validation import (
    ValidationError,
    parse_requirements_file,
    sanitize_app_name,
)
from pyexe_builder.core.version_info import write_version_info_file
from pyexe_builder.i18n import SUPPORTED_LANGUAGES, t
from pyexe_builder.ui.theme import THEMES, ThemeTokens, build_stylesheet, get_theme
from pyexe_builder.ui.widgets import (
    AdvancedTab,
    ConsoleOutput,
    DependenciesTab,
    MetadataTab,
    SettingsTab,
)


def _split_lines(text: str) -> tuple[str, ...]:
    return tuple(line.strip() for line in text.splitlines() if line.strip())


def _parse_bool_setting(raw: object, default: bool = True) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    if isinstance(raw, str):
        lowered = raw.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    return default


def load_bundled_fonts() -> str:
    """Register bundled JetBrainsMono Nerd Font faces and return resolved family name."""
    loaded_family = "JetBrainsMono Nerd Font"
    for filename in FONT_FILES:
        path = asset_path("fonts", filename)
        if not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                loaded_family = families[0]
    return loaded_family


class BuildWorker(QThread):
    """Background build thread executing optional pip installs and PyInstaller."""

    log_line = pyqtSignal(str, str)  # type: ignore[call-arg]
    progress = pyqtSignal(int)  # type: ignore[call-arg]
    completed = pyqtSignal(object)  # type: ignore[call-arg]

    def __init__(
        self,
        command: list[str],
        *,
        cwd: Path,
        output_dir: Path,
        approved_deps: list[str],
        version_file: Path | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._command = command
        self._cwd = cwd
        self._output_dir = output_dir
        self._approved_deps = approved_deps
        self._version_file = version_file
        self._runner = SubprocessBuildRunner()

    def cancel(self) -> None:
        self._runner.cancel()

    def run(self) -> None:
        result: BuildResult | None = None
        try:
            if self._approved_deps:
                self.progress.emit(15)
                ok, failed = install_requirements_subprocess(
                    self._approved_deps,
                    on_log=lambda msg, lvl: self.log_line.emit(msg, lvl),
                    cancel_check=lambda: self._runner.is_cancelled,
                )
                if self._runner.is_cancelled:
                    result = BuildResult(
                        status=BuildStatus.CANCELLED,
                        return_code=-1,
                        duration_seconds=0.0,
                        command=tuple(self._command),
                        output_dir=self._output_dir,
                        error_message="Build cancelled during dependency installation.",
                    )
                elif not ok:
                    result = BuildResult(
                        status=BuildStatus.FAILED,
                        return_code=-1,
                        duration_seconds=0.0,
                        command=tuple(self._command),
                        output_dir=self._output_dir,
                        error_message=f"Dependency installation failed: {', '.join(failed)}",
                    )
                else:
                    self.progress.emit(35)
            else:
                self.progress.emit(10)

            if result is None:
                result = self._runner.run(
                    self._command,
                    cwd=self._cwd,
                    on_log=lambda msg, lvl: self.log_line.emit(msg, lvl),
                    output_dir=self._output_dir,
                )
        except Exception as exc:  # pragma: no cover - defensive guard for unexpected thread crash
            result = BuildResult(
                status=BuildStatus.FAILED,
                return_code=-1,
                duration_seconds=0.0,
                command=tuple(self._command),
                output_dir=self._output_dir,
                error_message=f"Unexpected build error: {exc}",
            )
        finally:
            if self._version_file is not None:
                try:
                    self._version_file.unlink(missing_ok=True)
                except OSError:
                    pass

        self.progress.emit(100 if result.status == BuildStatus.SUCCESS else 0)
        self.completed.emit(result)


class MainWindow(QMainWindow):
    """Primary Precision Workbench window for PyExe-Builder v2."""

    def __init__(self, *, font_family: str | None = None) -> None:
        super().__init__()
        self._font_family = font_family or load_bundled_fonts()
        self._settings = QSettings("VoxDroid", "PyExe-Builder")
        self._lang = "en"
        self._theme_name = "light"
        self._font_size = 12
        self._animations_enabled = True
        self._worker: BuildWorker | None = None
        self._is_building = False
        self._ui_ready = False
        self._has_valid_command = False
        self._status_key = "status_ready"
        self._tab_anim: QPropertyAnimation | None = None
        self._tray_icon: QSystemTrayIcon | None = None

        self.setMinimumSize(960, 660)
        self.resize(1240, 780)
        self.setWindowIcon(self._load_app_icon())

        self._build_ui()
        self._load_settings()
        self._apply_theme()
        self._retranslate()
        self._setup_tray()
        self._ui_ready = True
        self._refresh_command_preview()

    def _load_app_icon(self) -> QIcon:
        preferred = (
            icon_path("app_icon.ico") if sys.platform == "win32" else icon_path("app_icon.png")
        )
        if preferred.is_file():
            return QIcon(str(preferred))
        fallback = icon_path("app_icon.png")
        if fallback.is_file():
            return QIcon(str(fallback))
        return QIcon()

    def _load_settings(self) -> None:
        saved_theme = str(self._settings.value("theme", "light"))
        saved_lang = str(self._settings.value("language", "en"))
        try:
            saved_size = int(str(self._settings.value("font_size", "12")))
        except ValueError:
            saved_size = 12
        saved_anim = _parse_bool_setting(self._settings.value("animations", True), default=True)

        self._theme_name = saved_theme if saved_theme in THEMES else "light"
        self._lang = saved_lang if saved_lang in SUPPORTED_LANGUAGES else "en"
        self._font_size = max(10, min(16, saved_size))
        self._animations_enabled = saved_anim

        self.settings_tab.set_theme_name(self._theme_name)
        self.settings_tab.set_lang_code(self._lang)
        self.settings_tab.set_font_size(self._font_size)
        self.settings_tab.set_animations_enabled(self._animations_enabled)

    def _save_settings(self) -> None:
        self._settings.setValue("theme", self._theme_name)
        self._settings.setValue("language", self._lang)
        self._settings.setValue("font_size", self._font_size)
        self._settings.setValue("animations", self._animations_enabled)

    def closeEvent(self, event: QCloseEvent | None) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            if not self._worker.wait(2000):
                self._worker.terminate()
                self._worker.wait(500)
        if self._tray_icon is not None:
            self._tray_icon.hide()
        self._save_settings()
        super().closeEvent(event)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self._load_app_icon(), self)
        menu = QMenu(self)
        self._tray_show_action = QAction(self)
        self._tray_show_action.triggered.connect(self._restore_from_tray)
        self._tray_exit_action = QAction(self)
        self._tray_exit_action.triggered.connect(self.close)
        menu.addAction(self._tray_show_action)
        menu.addSeparator()
        menu.addAction(self._tray_exit_action)
        tray.setContextMenu(menu)
        tray.show()
        self._tray_icon = tray
        self._retranslate_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _themed_icon(self, icon_name: str, variant: str | None = None) -> QIcon:
        folder = variant if variant is not None else self._theme_name
        path = icon_path(icon_name, variant=folder)
        if path.is_file():
            return QIcon(str(path))
        return QIcon()

    def _wrap_scroll(self, widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        return scroll

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Header bar
        header = QFrame()
        header.setObjectName("TopHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 12, 18, 12)
        header_layout.setSpacing(12)

        logo_label = QLabel()
        logo_label.setObjectName("HeaderLogo")
        logo_pixmap = QPixmap(str(icon_path("app_icon.png")))
        if not logo_pixmap.isNull():
            logo_label.setPixmap(
                logo_pixmap.scaled(
                    32,
                    32,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        header_layout.addWidget(logo_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.title_label = QLabel()
        self.title_label.setObjectName("AppTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("AppSubtitle")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.subtitle_label)
        header_layout.addLayout(title_col)

        header_layout.addStretch(1)

        self.version_pill = QLabel(f"v{__version__}")
        self.version_pill.setObjectName("VersionPill")
        header_layout.addWidget(self.version_pill)

        root_layout.addWidget(header)

        # Main split workbench
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setContentsMargins(16, 14, 16, 14)

        # Left pane: tabbed configuration
        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(18, 18))
        self.main_tab = self._build_main_tab()
        self.metadata_tab = MetadataTab(on_change=self._refresh_command_preview)
        self.deps_tab = DependenciesTab(on_change=self._refresh_command_preview)
        self.advanced_tab = AdvancedTab(
            on_browse_upx=self._browse_upx_dir,
            on_change=self._refresh_command_preview,
        )
        self.settings_tab = SettingsTab(on_settings_changed=self._on_settings_changed)

        self.tabs.addTab(self._wrap_scroll(self.main_tab), "")
        self.tabs.addTab(self._wrap_scroll(self.metadata_tab), "")
        self.tabs.addTab(self._wrap_scroll(self.deps_tab), "")
        self.tabs.addTab(self._wrap_scroll(self.advanced_tab), "")
        self.tabs.addTab(self._wrap_scroll(self.settings_tab), "")
        self.tabs.currentChanged.connect(self._animate_current_tab)

        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        left_layout.setContentsMargins(0, 0, 10, 0)
        left_layout.addWidget(self.tabs)

        # Right pane: command preview + console output
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(10, 0, 0, 0)
        right_layout.setSpacing(10)

        cmd_header = QHBoxLayout()
        self.cmd_title_label = QLabel()
        self.cmd_title_label.setObjectName("SectionHeading")
        self.copy_cmd_btn = QPushButton()
        self.copy_cmd_btn.setIconSize(QSize(15, 15))
        self.copy_cmd_btn.clicked.connect(self._copy_command_preview)
        cmd_header.addWidget(self.cmd_title_label)
        cmd_header.addStretch(1)
        cmd_header.addWidget(self.copy_cmd_btn)
        right_layout.addLayout(cmd_header)

        self.command_preview = QPlainTextEdit()
        self.command_preview.setObjectName("CommandPreview")
        self.command_preview.setReadOnly(True)
        self.command_preview.setMinimumHeight(104)
        self.command_preview.setMaximumHeight(124)
        right_layout.addWidget(self.command_preview)

        console_header = QHBoxLayout()
        self.console_title_label = QLabel()
        self.console_title_label.setObjectName("SectionHeading")
        self.clear_console_btn = QPushButton()
        self.clear_console_btn.setIconSize(QSize(15, 15))
        self.clear_console_btn.clicked.connect(self._clear_console)
        console_header.addWidget(self.console_title_label)
        console_header.addStretch(1)
        console_header.addWidget(self.clear_console_btn)
        right_layout.addLayout(console_header)

        self.console = ConsoleOutput(get_theme(self._theme_name))
        right_layout.addWidget(self.console, 1)

        splitter.addWidget(left_container)
        splitter.addWidget(right_container)
        splitter.setStretchFactor(0, 54)
        splitter.setStretchFactor(1, 46)
        root_layout.addWidget(splitter, 1)

        # Footer action bar
        footer = QFrame()
        footer.setObjectName("FooterBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(18, 10, 18, 10)
        footer_layout.setSpacing(12)

        self.status_label = QLabel()
        self.status_label.setObjectName("MutedLabel")
        self.status_label.setMinimumWidth(140)
        self.status_label.setMaximumWidth(280)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedWidth(220)

        self.progress_label = QLabel("0%")
        self.progress_label.setObjectName("MutedLabel")
        self.progress_label.setFixedWidth(36)

        self.cancel_button = QPushButton()
        self.cancel_button.setObjectName("DangerButton")
        self.cancel_button.setIconSize(QSize(16, 16))
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_build)

        self.build_button = QPushButton()
        self.build_button.setObjectName("PrimaryButton")
        self.build_button.setIconSize(QSize(16, 16))
        self.build_button.clicked.connect(self.start_build)

        footer_layout.addWidget(self.status_label)
        footer_layout.addWidget(self.progress_bar)
        footer_layout.addWidget(self.progress_label)
        footer_layout.addStretch(1)
        footer_layout.addWidget(self.cancel_button)
        footer_layout.addWidget(self.build_button)
        root_layout.addWidget(footer)

    def _build_main_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(12)

        self.script_group = QGroupBox()
        form = QFormLayout(self.script_group)
        form.setSpacing(10)

        self.script_label = QLabel()
        script_row = QHBoxLayout()
        self.script_edit = QLineEdit()
        self.script_edit.textChanged.connect(self._on_script_text_changed)
        self.script_browse_btn = QPushButton()
        self.script_browse_btn.setIconSize(QSize(15, 15))
        self.script_browse_btn.clicked.connect(self._browse_script)
        script_row.addWidget(self.script_edit, 1)
        script_row.addWidget(self.script_browse_btn)

        self.output_label = QLabel()
        output_row = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.textChanged.connect(self._refresh_command_preview)
        self.output_browse_btn = QPushButton()
        self.output_browse_btn.setIconSize(QSize(15, 15))
        self.output_browse_btn.clicked.connect(self._browse_output_dir)
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(self.output_browse_btn)

        self.icon_label = QLabel()
        icon_row = QHBoxLayout()
        self.icon_edit = QLineEdit()
        self.icon_edit.textChanged.connect(self._refresh_command_preview)
        self.icon_browse_btn = QPushButton()
        self.icon_browse_btn.setIconSize(QSize(15, 15))
        self.icon_browse_btn.clicked.connect(self._browse_icon)
        icon_row.addWidget(self.icon_edit, 1)
        icon_row.addWidget(self.icon_browse_btn)

        self.app_name_label = QLabel()
        self.app_name_edit = QLineEdit()
        self.app_name_edit.textChanged.connect(self._refresh_command_preview)

        form.addRow(self.script_label, script_row)
        form.addRow(self.output_label, output_row)
        form.addRow(self.icon_label, icon_row)
        form.addRow(self.app_name_label, self.app_name_edit)
        layout.addWidget(self.script_group)

        self.mode_group = QGroupBox()
        mode_layout = QVBoxLayout(self.mode_group)
        mode_layout.setSpacing(8)

        self.onefile_check = QCheckBox()
        self.onefile_check.setChecked(True)
        self.no_console_check = QCheckBox()
        self.uac_check = QCheckBox()
        self.clean_check = QCheckBox()
        self.clean_check.setChecked(True)

        for chk in (self.onefile_check, self.no_console_check, self.uac_check, self.clean_check):
            chk.stateChanged.connect(self._refresh_command_preview)
            mode_layout.addWidget(chk)

        layout.addWidget(self.mode_group)
        layout.addStretch(1)
        return page

    def _on_script_text_changed(self, text: str) -> None:
        cleaned = text.strip()
        if cleaned and not self.app_name_edit.text().strip():
            stem = Path(cleaned).stem
            if stem:
                self.app_name_edit.setText(stem)
        self._refresh_command_preview()

    def _set_progress(self, value: int) -> None:
        clamped = max(0, min(100, value))
        self.progress_bar.setValue(clamped)
        self.progress_label.setText(f"{clamped}%")

    def _apply_theme(self) -> None:
        tokens: ThemeTokens = get_theme(self._theme_name)
        app: object = QApplication.instance()
        qss = build_stylesheet(tokens, font_family=self._font_family, font_size=self._font_size)
        if isinstance(app, QApplication):
            app.setFont(QFont(self._font_family, self._font_size))
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)

        self.console.set_theme(tokens)
        self._refresh_icons()

    def _refresh_icons(self) -> None:
        self.tabs.setTabIcon(0, self._themed_icon("tab_main"))
        self.tabs.setTabIcon(1, self._themed_icon("tab_metadata"))
        self.tabs.setTabIcon(2, self._themed_icon("tab_dependencies"))
        self.tabs.setTabIcon(3, self._themed_icon("tab_advanced"))
        self.tabs.setTabIcon(4, self._themed_icon("tab_settings"))

        browse_icon = self._themed_icon("action_browse")
        for btn in (
            self.script_browse_btn,
            self.output_browse_btn,
            self.icon_browse_btn,
            self.advanced_tab.upx_browse_btn,
        ):
            btn.setIcon(browse_icon)

        self.copy_cmd_btn.setIcon(self._themed_icon("action_copy"))
        self.clear_console_btn.setIcon(self._themed_icon("action_clear"))
        self.build_button.setIcon(self._themed_icon("action_build", variant="dark"))
        self.cancel_button.setIcon(self._themed_icon("action_cancel"))

    def _animate_current_tab(self, index: int) -> None:
        if not self._animations_enabled:
            return
        widget = self.tabs.widget(index)
        if widget is None:
            return
        if self._tab_anim is not None:
            self._tab_anim.stop()
            self._tab_anim = None
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(140)
        anim.setStartValue(0.35)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: self._cleanup_animation(widget))
        self._tab_anim = anim
        anim.start()

    def _cleanup_animation(self, widget: QWidget) -> None:
        widget.setGraphicsEffect(None)
        self._tab_anim = None

    def _on_settings_changed(self) -> None:
        if not self._ui_ready:
            return
        self._theme_name = self.settings_tab.current_theme_name()
        self._lang = self.settings_tab.current_lang_code()
        self._font_size = self.settings_tab.font_spin.value()
        self._animations_enabled = self.settings_tab.anim_check.isChecked()
        self._save_settings()
        self._apply_theme()
        self._retranslate()

    def _retranslate(self) -> None:
        lang = self._lang
        self.setWindowTitle(f"{t(lang, 'app_title')} v{__version__}")
        self.title_label.setText(t(lang, "app_title"))
        self.subtitle_label.setText(t(lang, "subtitle"))

        self.tabs.setTabText(0, t(lang, "tab_main"))
        self.tabs.setTabText(1, t(lang, "tab_metadata"))
        self.tabs.setTabText(2, t(lang, "tab_dependencies"))
        self.tabs.setTabText(3, t(lang, "tab_advanced"))
        self.tabs.setTabText(4, t(lang, "tab_settings"))

        self.script_group.setTitle(t(lang, "script_group"))
        self.script_label.setText(t(lang, "script_label"))
        self.script_edit.setPlaceholderText(t(lang, "script_placeholder"))
        self.output_label.setText(t(lang, "output_label"))
        self.output_edit.setPlaceholderText(t(lang, "output_placeholder"))
        self.icon_label.setText(t(lang, "icon_label"))
        self.icon_edit.setPlaceholderText(t(lang, "icon_placeholder"))
        self.app_name_label.setText(t(lang, "app_name_label"))
        self.app_name_edit.setPlaceholderText(t(lang, "app_name_placeholder"))

        browse_text = t(lang, "browse")
        self.script_browse_btn.setText(browse_text)
        self.output_browse_btn.setText(browse_text)
        self.icon_browse_btn.setText(browse_text)

        self.mode_group.setTitle(t(lang, "mode_group"))
        self.onefile_check.setText(t(lang, "onefile"))
        self.no_console_check.setText(t(lang, "no_console"))
        self.uac_check.setText(t(lang, "uac_admin"))
        self.clean_check.setText(t(lang, "clean_build"))

        self.metadata_tab.retranslate(lang)
        self.deps_tab.retranslate(lang)
        self.advanced_tab.retranslate(lang)
        self.settings_tab.retranslate(lang)

        self.cmd_title_label.setText(t(lang, "cmd_preview_title"))
        self.copy_cmd_btn.setText(t(lang, "copy_cmd"))
        self.console_title_label.setText(t(lang, "console_title"))
        self.clear_console_btn.setText(t(lang, "clear_console"))
        self.build_button.setText(t(lang, "build_btn"))
        self.cancel_button.setText(t(lang, "cancel_btn"))
        self.status_label.setText(t(lang, self._status_key))
        self._retranslate_tray()

    def _retranslate_tray(self) -> None:
        if self._tray_icon is not None:
            self._tray_show_action.setText(t(self._lang, "tray_show"))
            self._tray_exit_action.setText(t(self._lang, "tray_exit"))

    def collect_build_config(self) -> BuildConfig:
        return BuildConfig(
            script_path=self.script_edit.text().strip(),
            output_dir=self.output_edit.text().strip(),
            app_name=self.app_name_edit.text().strip(),
            icon_path=self.icon_edit.text().strip(),
            one_file=self.onefile_check.isChecked(),
            no_console=self.no_console_check.isChecked(),
            admin_access=self.uac_check.isChecked(),
            clean=self.clean_check.isChecked(),
            debug_mode=self.advanced_tab.current_debug_mode(),
            strip=self.advanced_tab.strip_check.isChecked(),
            upx=not self.advanced_tab.no_upx_check.isChecked(),
            upx_dir=self.advanced_tab.upx_edit.text().strip(),
            disable_windowed_traceback=self.advanced_tab.disable_tb_check.isChecked(),
            hidden_imports=_split_lines(self.deps_tab.hidden_edit.toPlainText()),
            data_files=_split_lines(self.deps_tab.data_edit.toPlainText()),
            binary_files=_split_lines(self.deps_tab.binaries_edit.toPlainText()),
            auto_deps=self.deps_tab.auto_deps_check.isChecked(),
            metadata=VersionMetadata(
                version=self.metadata_tab.version_edit.text().strip() or "1.0.0.0",
                company_name=self.metadata_tab.company_edit.text().strip(),
                product_description=self.metadata_tab.description_edit.text().strip(),
                copyright_text=self.metadata_tab.copyright_edit.text().strip(),
            ),
        )

    def _refresh_command_preview(self) -> None:
        if not self._ui_ready:
            return
        config = self.collect_build_config()
        try:
            cmd, _warnings = build_pyinstaller_command(config)
            self.command_preview.setPlainText(format_command_preview(cmd))
            self._has_valid_command = True
            self.copy_cmd_btn.setEnabled(True)
        except ValidationError as exc:
            self.command_preview.setPlainText(f"# {exc}")
            self._has_valid_command = False
            self.copy_cmd_btn.setEnabled(False)

    def _copy_command_preview(self) -> None:
        if not self._has_valid_command:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.command_preview.toPlainText())
            self.copy_cmd_btn.setText(t(self._lang, "copied"))
            QTimer.singleShot(2000, self._reset_copy_button_label)

    def _reset_copy_button_label(self) -> None:
        self.copy_cmd_btn.setText(t(self._lang, "copy_cmd"))

    def _clear_console(self) -> None:
        self.console.clear()

    def _browse_script(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            t(self._lang, "dialog_select_script"),
            "",
            t(self._lang, "dialog_filter_python"),
        )
        if path:
            self.script_edit.setText(path)

    def _browse_output_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, t(self._lang, "dialog_select_output"))
        if path:
            self.output_edit.setText(path)

    def _browse_icon(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            t(self._lang, "dialog_select_icon"),
            "",
            t(self._lang, "dialog_filter_icons"),
        )
        if path:
            self.icon_edit.setText(path)

    def _browse_upx_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, t(self._lang, "dialog_select_upx"))
        if path:
            self.advanced_tab.upx_edit.setText(path)

    def start_build(self) -> None:
        if self._is_building or (self._worker is not None and self._worker.isRunning()):
            return

        config = self.collect_build_config()
        version_file: Path | None = None
        try:
            # Validate config first before creating any temporary files
            cmd, warnings = build_pyinstaller_command(config)
            script_path = Path(config.script_path).expanduser().resolve()
            safe_name = sanitize_app_name(config.app_name, fallback=script_path.stem)
            if sys.platform == "win32":
                work_root = (
                    Path(config.work_dir).expanduser().resolve()
                    if config.work_dir.strip()
                    else (script_path.parent / "build" / safe_name).resolve()
                )
                version_file = write_version_info_file(
                    config.metadata,
                    safe_name,
                    work_root,
                )
                cmd, warnings = build_pyinstaller_command(config, version_file=version_file)
        except ValidationError as exc:
            if version_file is not None:
                version_file.unlink(missing_ok=True)
            QMessageBox.warning(self, t(self._lang, "validation_error_title"), str(exc))
            return

        approved_deps: list[str] = []
        if config.auto_deps:
            req_path = script_path.parent / "requirements.txt"
            deps, skipped = parse_requirements_file(req_path)
            for item in skipped:
                self.console.append_message(f"Skipped unsafe requirements line: {item}", "WARNING")
            if deps:
                preview_items = deps[:15]
                if len(deps) > 15:
                    preview_items.append(f"... (+{len(deps) - 15} more)")
                answer = QMessageBox.question(
                    self,
                    t(self._lang, "confirm_deps_title"),
                    t(
                        self._lang,
                        "confirm_deps_body",
                        count=len(deps),
                        pkgs="\n".join(preview_items),
                    ),
                )
                if answer == QMessageBox.StandardButton.Yes:
                    approved_deps = deps

        for warn in warnings:
            self.console.append_message(warn, "WARNING")

        out_dir = (
            Path(config.output_dir).expanduser().resolve()
            if config.output_dir.strip()
            else script_path.parent / "dist"
        )
        self.command_preview.setPlainText(format_command_preview(cmd))
        self.console.append_message(f"Executing: {format_command_preview(cmd)}", "INFO")

        self._is_building = True
        self._status_key = "status_building"
        self.build_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.status_label.setText(t(self._lang, self._status_key))
        self._set_progress(5)

        self._worker = BuildWorker(
            cmd,
            cwd=script_path.parent,
            output_dir=out_dir,
            approved_deps=approved_deps,
            version_file=version_file,
            parent=self,
        )
        self._worker.log_line.connect(self.console.append_message)
        self._worker.progress.connect(self._set_progress)
        self._worker.completed.connect(self._on_build_completed)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()

    def cancel_build(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._status_key = "status_cancelling"
            self.status_label.setText(t(self._lang, self._status_key))
            self.cancel_button.setEnabled(False)
            self._worker.cancel()

    def _on_worker_finished(self) -> None:
        self._is_building = False
        self._worker = None
        self.build_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

    def _on_build_completed(self, result: BuildResult) -> None:
        self._is_building = False
        self.build_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

        if result.status == BuildStatus.SUCCESS:
            self._status_key = "status_success"
            self.status_label.setText(t(self._lang, self._status_key))
            self.console.append_message(
                f"Build succeeded in {result.duration_seconds:.1f}s -> {result.output_dir}",
                "SUCCESS",
            )
        elif result.status == BuildStatus.CANCELLED:
            self._status_key = "status_cancelled"
            self.status_label.setText(t(self._lang, self._status_key))
            self.console.append_message(result.error_message or "Build cancelled.", "WARNING")
        else:
            self._status_key = "status_failed"
            self.status_label.setText(t(self._lang, self._status_key))
            self.console.append_message(result.error_message or "Build failed.", "ERROR")
            if "No module named PyInstaller" in self.console.toPlainText():
                self.console.append_message(t(self._lang, "pyinstaller_missing_hint"), "WARNING")
