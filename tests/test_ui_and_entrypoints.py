from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

from pyexe_builder.core.models import BuildResult, BuildStatus, DebugMode
from pyexe_builder.ui.main_window import BuildWorker, MainWindow, _parse_bool_setting
from pyexe_builder.ui.theme import get_theme
from pyexe_builder.ui.widgets import AdvancedTab, ConsoleOutput, SettingsTab


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([])
    return app


def test_parse_bool_setting() -> None:
    assert _parse_bool_setting(True) is True
    assert _parse_bool_setting(False) is False
    assert _parse_bool_setting("1") is True
    assert _parse_bool_setting("false") is False
    assert _parse_bool_setting("weird", default=False) is False


def test_console_output_html_escaping(qapp: QApplication) -> None:
    console = ConsoleOutput(get_theme("light"))
    console.append_message("<script>alert(1)</script>", "<ERR>")
    console.append_message("fallback level", "CUSTOM")
    plain = console.toPlainText()
    assert "<script>alert(1)</script>" in plain
    assert "<ERR>" in plain
    assert "CUSTOM" in plain


def test_settings_and_advanced_tab_standalone(qapp: QApplication) -> None:
    adv = AdvancedTab()
    assert adv.current_debug_mode() == DebugMode.NONE
    adv.no_upx_check.setChecked(True)
    assert not adv.upx_edit.isEnabled()

    stab = SettingsTab()
    stab.set_lang_code("invalid_code")
    assert stab.current_lang_code() == "en"
    stab.set_font_size(99)
    assert stab.font_spin.value() == 16


def test_main_window_settings_still_work_after_build_completed(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    QSettings("VoxDroid", "PyExe-Builder").clear()
    win = MainWindow(font_family="JetBrainsMono Nerd Font")
    script = tmp_path / "demo.py"
    script.write_text("print('hi')\n", encoding="utf-8")

    # Simulate valid script and command copy
    win.script_edit.setText(str(script))
    assert win.app_name_edit.text() == "demo"
    assert win.copy_cmd_btn.isEnabled()
    win._copy_command_preview()
    assert win.copy_cmd_btn.text() == "Copied"
    win._reset_copy_button_label()
    assert win.copy_cmd_btn.text() == "Copy"

    # Simulate build completion across all 3 statuses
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

    # Failed build with missing PyInstaller hint
    win.console.append_message("No module named PyInstaller", "ERROR")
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

    # Cancelled build
    win._on_build_completed(
        BuildResult(
            status=BuildStatus.CANCELLED,
            return_code=-1,
            command=(),
            duration_seconds=0.2,
            error_message="cancelled",
        )
    )

    win.close()


def test_build_worker_runs_and_cleans_version_file(qapp: QApplication, tmp_path: Path) -> None:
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
    assert len(results) == 1
    assert results[0].status == BuildStatus.SUCCESS
    assert 100 in progresses


def test_main_window_browse_and_validation_dialog(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    QSettings("VoxDroid", "PyExe-Builder").clear()
    win = MainWindow(font_family="JetBrainsMono Nerd Font")
    script = tmp_path / "sample.py"
    script.write_text("print('ok')\n", encoding="utf-8")

    warned: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: warned.append("warned"))
    win.script_edit.setText("")
    assert not win.copy_cmd_btn.isEnabled()
    win.start_build()
    assert warned == ["warned"]

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args: (str(script), ""))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args: str(tmp_path))
    win._browse_script()
    win._browse_output_dir()
    win._browse_icon()
    win._browse_upx_dir()
    assert win.script_edit.text() == str(script)
    assert win.output_edit.text() == str(tmp_path)
    win.close()
