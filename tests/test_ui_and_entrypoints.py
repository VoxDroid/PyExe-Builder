from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QPointF, QSettings, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent, QFontDatabase, QPixmap
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox, QSystemTrayIcon

import pyexe_builder.ui.main_window as mw_mod
from pyexe_builder.core.command import build_pyinstaller_command as orig_build_pyinstaller_command
from pyexe_builder.core.models import BuildConfig, BuildResult, BuildStatus, DebugMode
from pyexe_builder.core.profiles import save_profile
from pyexe_builder.core.resources import icon_path as orig_icon_path_fn
from pyexe_builder.core.validation import ValidationError
from pyexe_builder.ui.main_window import (
    BuildWorker,
    MainWindow,
    _parse_bool_setting,
    load_bundled_fonts,
)
from pyexe_builder.ui.theme import get_theme
from pyexe_builder.ui.widgets import (
    AdvancedTab,
    ConsoleOutput,
    DependenciesTab,
    MetadataTab,
    SettingsTab,
)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app: object = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([])
    return app


@pytest.fixture(autouse=True)
def _isolate_qsettings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ini_path = tmp_path / "test_settings.ini"

    def _fake_settings(*_args: object, **_kwargs: object) -> QSettings:
        return QSettings(str(ini_path), QSettings.Format.IniFormat)

    monkeypatch.setattr(mw_mod, "QSettings", _fake_settings)


def test_parse_bool_setting_and_bundled_fonts(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert _parse_bool_setting(True) is True
    assert _parse_bool_setting(False) is False
    assert _parse_bool_setting(1) is True
    assert _parse_bool_setting(0) is False
    assert _parse_bool_setting("1") is True
    assert _parse_bool_setting("false") is False
    assert _parse_bool_setting("weird", default=False) is False
    assert _parse_bool_setting(object(), default=True) is True

    # load_bundled_fonts real call
    fam = load_bundled_fonts()
    assert fam

    # Missing font file branch
    monkeypatch.setattr(mw_mod, "asset_path", lambda *_a: tmp_path / "no_such_font.ttf")
    assert load_bundled_fonts() == "JetBrainsMono Nerd Font"

    # addApplicationFont returning -1 and empty families branches
    dummy_font = tmp_path / "dummy.ttf"
    dummy_font.write_bytes(b"")
    monkeypatch.setattr(mw_mod, "asset_path", lambda *_a: dummy_font)
    monkeypatch.setattr(QFontDatabase, "addApplicationFont", lambda _p: -1)
    assert load_bundled_fonts() == "JetBrainsMono Nerd Font"

    monkeypatch.setattr(QFontDatabase, "addApplicationFont", lambda _p: 42)
    monkeypatch.setattr(QFontDatabase, "applicationFontFamilies", lambda _i: [])
    assert load_bundled_fonts() == "JetBrainsMono Nerd Font"


def test_standalone_widgets_and_console(qapp: QApplication) -> None:
    console = ConsoleOutput(get_theme("light"))
    console.append_message("<script>alert(1)</script>", "<ERR>")
    console.append_message("fallback level", "CUSTOM")
    console.append_message("ok line", "SUCCESS")
    plain = console.toPlainText()
    assert "<script>alert(1)</script>" in plain
    assert "<ERR>" in plain
    assert "CUSTOM" in plain
    assert "SUCCESS" in plain

    # Standalone tabs without callbacks cover on_change is None branches
    meta = MetadataTab()
    meta.retranslate("en")
    deps = DependenciesTab()
    deps.retranslate("en")

    adv = AdvancedTab()
    assert adv.current_debug_mode() == DebugMode.NONE
    adv.set_debug_mode(DebugMode.IMPORTS)
    assert adv.current_debug_mode() == DebugMode.IMPORTS
    adv.set_debug_mode("not_a_mode")  # type: ignore[arg-type]
    assert adv.current_debug_mode() == DebugMode.IMPORTS
    adv.no_upx_check.setChecked(True)
    assert not adv.upx_edit.isEnabled()

    stab = SettingsTab()
    stab.set_theme_name("nonexistent_theme")
    assert stab.current_theme_name() == "light"
    stab.set_lang_code("invalid_code")
    assert stab.current_lang_code() == "en"
    stab.set_font_size(99)
    assert stab.font_spin.value() == 16


def test_build_worker_all_branches(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Success without deps + version file cleanup
    ver_file = tmp_path / "temp_ver.txt"
    ver_file.write_text("# UTF-8\n", encoding="utf-8")
    results: list[BuildResult] = []
    progresses: list[int] = []

    worker = BuildWorker(
        [sys.executable, "-c", "print('INFO: worker ok')"],
        cwd=tmp_path,
        output_dir=tmp_path,
        approved_deps=[],
        version_file=ver_file,
    )
    worker.progress.connect(progresses.append)
    worker.completed.connect(results.append)
    worker.run()
    assert not ver_file.exists()
    assert results[0].status == BuildStatus.SUCCESS
    assert 100 in progresses

    # 2. Approved deps succeed -> runs command -> version_file is None
    monkeypatch.setattr(
        mw_mod,
        "install_requirements_subprocess",
        lambda deps, on_log=None, cancel_check=None: (
            on_log("installed", "INFO") if on_log else None,
            cancel_check() if cancel_check else False,
            (True, []),
        )[-1],
    )
    res_deps_ok: list[BuildResult] = []
    w2 = BuildWorker(
        [sys.executable, "-c", "print('ok')"],
        cwd=tmp_path,
        output_dir=tmp_path,
        approved_deps=["requests"],
        version_file=None,
    )
    w2.completed.connect(res_deps_ok.append)
    w2.run()
    assert res_deps_ok[0].status == BuildStatus.SUCCESS

    # 3. Approved deps fail -> skips PyInstaller run
    monkeypatch.setattr(
        mw_mod,
        "install_requirements_subprocess",
        lambda _deps, **_kw: (False, ["badpkg"]),
    )
    res_deps_fail: list[BuildResult] = []
    w3 = BuildWorker(
        [sys.executable, "-c", "print('never')"],
        cwd=tmp_path,
        output_dir=tmp_path,
        approved_deps=["badpkg"],
        version_file=None,
    )
    w3.completed.connect(res_deps_fail.append)
    w3.run()
    assert res_deps_fail[0].status == BuildStatus.FAILED
    assert "badpkg" in res_deps_fail[0].error_message

    # 4. Approved deps cancelled via worker.cancel()
    w4 = BuildWorker(
        [sys.executable, "-c", "print('never')"],
        cwd=tmp_path,
        output_dir=tmp_path,
        approved_deps=["requests"],
        version_file=None,
    )

    def _cancel_mid(_deps: object, **_kw: object) -> tuple[bool, list[str]]:
        w4.cancel()
        return False, []

    monkeypatch.setattr(mw_mod, "install_requirements_subprocess", _cancel_mid)
    res_deps_cancel: list[BuildResult] = []
    w4.completed.connect(res_deps_cancel.append)
    w4.run()
    assert res_deps_cancel[0].status == BuildStatus.CANCELLED


def test_main_window_settings_icons_tray_and_events(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Seed corrupted font_size in QSettings to cover ValueError fallback
    s = QSettings(str(tmp_path / "test_settings.ini"), QSettings.Format.IniFormat)
    s.setValue("font_size", "not_a_number")

    # Enable tray path via monkeypatch
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    win = MainWindow(font_family="JetBrainsMono Nerd Font")
    assert win._tray_icon is not None
    win._restore_from_tray()

    # Cover _load_app_icon fallback and missing branches
    orig_icon_path = orig_icon_path_fn
    missing_path = tmp_path / "missing_icon.png"
    monkeypatch.setattr(
        mw_mod,
        "icon_path",
        lambda name, variant="root": (
            missing_path if name == "app_icon.ico" else orig_icon_path(name, variant=variant)
        ),
    )
    monkeypatch.setattr(sys, "platform", "win32")
    assert not win._load_app_icon().isNull()

    monkeypatch.setattr(mw_mod, "icon_path", lambda _name, variant="root": missing_path)
    assert win._load_app_icon().isNull()
    assert win._themed_icon("tab_main").isNull()
    assert win._stateful_build_icon().isNull()
    monkeypatch.setattr(mw_mod, "icon_path", orig_icon_path)
    monkeypatch.setattr(sys, "platform", "linux")

    # Cover _apply_theme fallback when QApplication.instance() is None
    monkeypatch.setattr(QApplication, "instance", lambda: None)
    win._apply_theme()
    monkeypatch.setattr(QApplication, "instance", lambda: qapp)

    # Cover _on_settings_changed guard when _ui_ready is False
    win._ui_ready = False
    win._on_settings_changed()
    win._ui_ready = True

    # Cover eventFilter hover enter/leave/enabled-change on cancel_button
    win.cancel_button.setEnabled(True)
    win.eventFilter(win.cancel_button, QEvent(QEvent.Type.Enter))
    win.eventFilter(win.cancel_button, QEvent(QEvent.Type.Leave))
    win.eventFilter(win.cancel_button, QEvent(QEvent.Type.FocusIn))
    win.eventFilter(win.build_button, QEvent(QEvent.Type.Enter))
    win.cancel_button.setEnabled(False)

    # Cover tab animation (enabled, rapid re-trigger, invalid index, disabled)
    win._animations_enabled = True
    win._animate_current_tab(1)
    win._animate_current_tab(2)  # stops previous animation
    win._animate_current_tab(999)  # widget is None
    w_tab = win.tabs.widget(2)
    assert w_tab is not None
    win._cleanup_animation(w_tab)
    win._animations_enabled = False
    win._animate_current_tab(0)

    # Cover _on_app_name_edited and _on_script_text_changed branches (auto vs manual vs empty stem)
    win.script_edit.setText("")
    win._on_script_text_changed("...")  # _safe_stem returns ""
    win._on_app_name_edited("manual_name")
    assert win._app_name_is_auto is False
    win.script_edit.setText(str(tmp_path / "demo.py"))
    win._on_app_name_edited("")
    assert win._app_name_is_auto is True

    # Simulate valid script and command copy (both valid and invalid states)
    script = tmp_path / "demo.py"
    script.write_text("print('hi')\n", encoding="utf-8")
    win.script_edit.setText("")
    assert not win.copy_cmd_btn.isEnabled()
    win._copy_command_preview()  # early return when invalid

    win.script_edit.setText(str(script))
    assert win.app_name_edit.text() == "demo"
    assert win.copy_cmd_btn.isEnabled()
    win._copy_command_preview()
    assert win.copy_cmd_btn.text() == "Copied"
    win._reset_copy_button_label()
    assert win.copy_cmd_btn.text() == "Copy"

    # Clipboard returning None branch
    monkeypatch.setattr(QApplication, "clipboard", lambda: None)
    win._copy_command_preview()
    monkeypatch.undo()

    # Clear console
    win.console.append_message("temp", "INFO")
    win._clear_console()
    assert win.console.toPlainText() == ""

    # Build completion statuses + PyInstaller missing hint via _on_worker_log_line
    win._on_build_completed(
        BuildResult(
            status=BuildStatus.SUCCESS,
            return_code=0,
            command=(),
            duration_seconds=1.2,
            output_dir=tmp_path,
        )
    )
    assert win._ui_ready is True

    # Regression check: theme & language changes MUST still apply after build completes!
    win.settings_tab.theme_combo.setCurrentIndex(1)
    assert win._theme_name == "dark"
    win.settings_tab.lang_combo.setCurrentIndex(1)
    assert win._lang == "es"
    assert win.tabs.tabText(0) == "Compilar"

    win._saw_missing_pyinstaller = False
    win._on_build_completed(
        BuildResult(
            status=BuildStatus.FAILED,
            return_code=2,
            command=(),
            duration_seconds=0.1,
            error_message="generic fail",
        )
    )
    win._on_worker_log_line("Normal info line", "INFO")
    win._on_worker_log_line("No module named PyInstaller", "ERROR")
    win._on_build_completed(
        BuildResult(
            status=BuildStatus.FAILED,
            return_code=1,
            command=(),
            duration_seconds=0.5,
            error_message="failed",
        )
    )
    assert "pip install pyinstaller" in win.console.toPlainText()

    win._on_build_completed(
        BuildResult(
            status=BuildStatus.CANCELLED,
            return_code=-1,
            command=(),
            duration_seconds=0.2,
            error_message="cancelled",
        )
    )

    # Cover logo_pixmap.isNull() branch in _build_ui
    monkeypatch.setattr(QPixmap, "isNull", lambda _self: True)
    win_null_logo = MainWindow(font_family="JetBrainsMono Nerd Font")
    win_null_logo.close()

    # Cover closeEvent with a running worker
    class _RunningWorker:
        def __init__(self) -> None:
            self.cancelled = False
            self.waited = False

        def isRunning(self) -> bool:  # noqa: N802
            return True

        def cancel(self) -> None:
            self.cancelled = True

        def wait(self, _ms: int) -> bool:
            self.waited = True
            return True

    rw = _RunningWorker()
    win._worker = rw
    win.close()
    assert rw.cancelled and rw.waited


def test_main_window_drag_drop_profiles_export_and_open_output(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    win = MainWindow(font_family="JetBrainsMono Nerd Font")

    script = tmp_path / "sample.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    icon = tmp_path / "app.png"
    icon.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
    other = tmp_path / "readme.txt"
    other.write_text("hello", encoding="utf-8")
    subdir = tmp_path / "folder"
    subdir.mkdir()

    # Drag & drop events: None, while building, non-local URL, valid local URLs
    win.dragEnterEvent(None)
    win.dropEvent(None)

    mime_http = QMimeData()
    mime_http.setUrls([QUrl("https://example.com/a.py")])
    ev_drag_http = QDragEnterEvent(
        QPointF(0, 0).toPoint(),
        Qt.DropAction.CopyAction,
        mime_http,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dragEnterEvent(ev_drag_http)
    assert not ev_drag_http.isAccepted()

    mime_empty = QMimeData()
    ev_drop_empty = QDropEvent(
        QPointF(0, 0),
        Qt.DropAction.CopyAction,
        mime_empty,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dropEvent(ev_drop_empty)

    # Valid profile JSON for drop test (with all risky flags)
    risky_profile = tmp_path / "risky.json"
    save_profile(
        BuildConfig(
            script_path=str(script),
            app_name="risky_app",
            admin_access=True,
            auto_deps=True,
            runtime_hooks=("hook.py",),
            upx_dir=str(subdir),
        ),
        risky_profile,
    )

    mime_local = QMimeData()
    mime_local.setUrls(
        [
            QUrl("https://ignored.example/x"),
            QUrl.fromLocalFile(str(subdir)),
            QUrl.fromLocalFile(str(script)),
            QUrl.fromLocalFile(str(risky_profile)),
            QUrl.fromLocalFile(str(icon)),
            QUrl.fromLocalFile(str(other)),
        ]
    )
    ev_drag_ok = QDragEnterEvent(
        QPointF(0, 0).toPoint(),
        Qt.DropAction.CopyAction,
        mime_local,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dragEnterEvent(ev_drag_ok)
    assert ev_drag_ok.isAccepted()

    ev_drop_ok = QDropEvent(
        QPointF(0, 0),
        Qt.DropAction.CopyAction,
        mime_local,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dropEvent(ev_drop_ok)
    assert win.script_edit.text() == str(script)
    assert win.icon_edit.text() == str(icon)
    assert "admin_access" in win.console.toPlainText()

    # Reset defaults
    win.reset_defaults()
    assert win.script_edit.text() == ""

    # Save & load preset (while building, cancelled dialog, valid, and ValidationError)
    warned: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: warned.append(str(_args[-1])))

    win._is_building = True
    win._save_preset()
    win._load_preset()
    win._is_building = False

    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: ("", ""))
    win._save_preset()

    saved_preset = tmp_path / "saved.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(saved_preset), ""))
    win._save_preset()
    assert saved_preset.is_file()

    # Save preset ValidationError
    monkeypatch.setattr(
        mw_mod,
        "save_profile",
        lambda *_a: (_ for _ in ()).throw(ValidationError("save boom")),
    )
    win._save_preset()
    assert any("save boom" in w for w in warned)

    # Load preset cancelled, valid (non-risky), and invalid
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: ("", ""))
    win._load_preset()

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: (str(saved_preset), ""))
    win._load_preset()

    bad_preset = tmp_path / "bad.json"
    bad_preset.write_text("{bad", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: (str(bad_preset), ""))
    win._load_preset()
    assert len(warned) >= 2

    # Export console log: empty console, cancelled dialog, success, OSError
    win._clear_console()
    win._export_console_log()  # empty console message
    win.console.append_message("build log line", "INFO")

    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: ("", ""))
    win._export_console_log()

    log_file = tmp_path / "build.log"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(log_file), ""))
    win._export_console_log()
    assert "build log line" in log_file.read_text(encoding="utf-8")

    monkeypatch.setattr(
        Path,
        "write_text",
        lambda *_a, **_kw: (_ for _ in ()).throw(OSError("ro disk")),
    )
    win._export_console_log()
    assert any("ro disk" in w for w in warned)
    monkeypatch.undo()

    # _resolve_output_dir & _open_output_folder (all 4 branches + openUrl True/False)
    win.reset_defaults()
    assert win._resolve_output_dir() is None
    win._open_output_folder()  # missing

    win.script_edit.setText(str(script))
    assert win._resolve_output_dir() == (tmp_path / "dist").resolve()

    win.output_edit.setText(str(subdir))
    assert win._resolve_output_dir() == subdir.resolve()

    win._last_output_dir = subdir
    assert win._resolve_output_dir() == subdir

    opened_urls: list[str] = []
    def _fake_open_url(u: QUrl) -> bool:
        opened_urls.append(u.toLocalFile())
        return True

    monkeypatch.setattr(QDesktopServices, "openUrl", _fake_open_url)
    win._open_output_folder()
    assert [Path(p) for p in opened_urls] == [subdir]

    monkeypatch.setattr(QDesktopServices, "openUrl", lambda _u: False)
    win._open_output_folder()
    assert "Could not open" in win.console.toPlainText()

    # Browse dialogs: empty cancel + non-empty selection
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: ("", ""))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a: "")
    win._browse_script()
    win._browse_output_dir()
    win._browse_icon()
    win._browse_upx_dir()
    win._browse_work_dir()
    win._browse_splash_image()

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: (str(script), ""))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a: str(tmp_path))
    win._browse_script()
    win._browse_output_dir()
    win._browse_icon()
    win._browse_upx_dir()
    win._browse_work_dir()
    win._browse_splash_image()
    assert win.script_edit.text() == str(script)
    assert win.output_edit.text() == str(tmp_path)
    assert win.advanced_tab.work_edit.text() == str(tmp_path)
    assert win.advanced_tab.splash_edit.text() == str(script)

    win.close()


def test_main_window_start_build_cancel_and_shortcuts(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    win = MainWindow(font_family="JetBrainsMono Nerd Font")

    script = tmp_path / "app.py"
    script.write_text("print('ok')\n", encoding="utf-8")

    warned: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: warned.append(str(_args[-1])))

    # 1. Validation error when script is empty
    win.script_edit.setText("")
    win.start_build()
    assert len(warned) == 1

    # 2. Validation error on win32 cleans up temporary version_file
    win.script_edit.setText(str(script))
    monkeypatch.setattr(sys, "platform", "win32")
    call_count = 0
    orig_build_cmd = orig_build_pyinstaller_command

    def _fail_second_build(cfg: BuildConfig, **kwargs: Any) -> tuple[list[str], list[str]]:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise ValidationError("second pass failed")
        return orig_build_cmd(cfg, **kwargs)

    monkeypatch.setattr(mw_mod, "build_pyinstaller_command", _fail_second_build)
    win.start_build()
    assert any("second pass failed" in w for w in warned)
    monkeypatch.setattr(mw_mod, "build_pyinstaller_command", orig_build_cmd)
    monkeypatch.setattr(sys, "platform", "linux")

    # 3. Auto-deps with >15 requirements + skipped item + QMessageBox Yes/No + warnings
    req_file = tmp_path / "requirements.txt"
    req_lines = [f"pkg{i}>=1.0" for i in range(17)] + ["--evil-flag"]
    req_file.write_text("\n".join(req_lines) + "\n", encoding="utf-8")
    win.deps_tab.auto_deps_check.setChecked(True)
    win.uac_check.setChecked(True)  # produces warning on linux

    started_workers: list[Any] = []

    class _FakeWorker:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.args = args
            self.kwargs = kwargs
            self.running = True
            self.cancelled = False
            self.log_line = _DummySignal()
            self.progress = _DummySignal()
            self.completed = _DummySignal()
            self.finished = _DummySignal()

        def start(self) -> None:
            started_workers.append(self)

        def isRunning(self) -> bool:  # noqa: N802
            return self.running

        def cancel(self) -> None:
            self.cancelled = True

        def wait(self, _ms: int) -> bool:
            return True

    class _DummySignal:
        def connect(self, _slot: Any) -> None:
            pass

    monkeypatch.setattr(mw_mod, "BuildWorker", _FakeWorker)
    monkeypatch.setattr(QMessageBox, "exec", lambda _self: QMessageBox.StandardButton.Yes)

    win.start_build()
    assert len(started_workers) == 1
    assert len(started_workers[0].kwargs["approved_deps"]) == 17
    assert win._is_building is True

    # Calling start_build while already building returns immediately
    win.start_build()
    assert len(started_workers) == 1

    # Escape shortcut while building calls cancel_build
    win._on_escape_shortcut()
    assert started_workers[0].cancelled is True

    # _on_worker_finished ignores stale sender
    monkeypatch.setattr(win, "sender", lambda: object())
    win._on_worker_finished()
    assert win._is_building is True

    # _on_worker_finished with current worker resets state
    monkeypatch.setattr(win, "sender", lambda: win._worker)
    win._on_worker_finished()
    assert win._is_building is False

    # Escape shortcut when not building & cancel_build when no worker -> no-op
    win._on_escape_shortcut()
    win.cancel_build()

    # 4. Auto-deps <=15 declined + explicit output/work dirs + win32 path
    req_file.write_text("requests>=2.0\n", encoding="utf-8")
    monkeypatch.setattr(QMessageBox, "exec", lambda _self: QMessageBox.StandardButton.No)
    win.output_edit.setText(str(tmp_path / "dist_explicit"))
    win.advanced_tab.work_edit.setText(str(tmp_path / "work_explicit"))
    monkeypatch.setattr(sys, "platform", "win32")
    win.start_build()
    assert len(started_workers) == 2
    assert started_workers[1].kwargs["approved_deps"] == []
    assert started_workers[1].kwargs["version_file"] is not None
    started_workers[1].kwargs["version_file"].unlink(missing_ok=True)
    win._is_building = False
    win._worker = None

    # 5. start_build with auto_deps=False
    win.deps_tab.auto_deps_check.setChecked(False)
    monkeypatch.setattr(sys, "platform", "linux")
    win.start_build()
    assert len(started_workers) == 3
    win._is_building = False
    win._worker = None
    win.deps_tab.auto_deps_check.setChecked(True)

    # 6. Auto-deps when requirements.txt has 0 valid deps
    req_file.write_text("# only comments\n", encoding="utf-8")
    monkeypatch.setattr(sys, "platform", "linux")
    win.start_build()
    assert len(started_workers) == 4
    win._is_building = False
    win._worker = None

    win.close()


def test_drag_and_drop_ignored_while_building(qapp: QApplication) -> None:
    win = MainWindow()
    win._is_building = True
    ignored_flags: list[str] = []

    class _FakeDragWhileBuilding:
        def ignore(self) -> None:
            ignored_flags.append("drag_ignored_while_building")

    win.dragEnterEvent(_FakeDragWhileBuilding())  # type: ignore[arg-type]
    win.dropEvent(_FakeDragWhileBuilding())  # type: ignore[arg-type]
    assert len(ignored_flags) == 2
    win.close()
