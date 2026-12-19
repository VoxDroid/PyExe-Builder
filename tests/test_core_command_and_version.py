from __future__ import annotations

import ast
import os
import shutil
import sys
from pathlib import Path

import pytest

from pyexe_builder.core.command import (
    build_pyinstaller_command,
    format_command_preview,
    resolve_python_executable,
)
from pyexe_builder.core.models import BuildConfig, DebugMode, VersionMetadata
from pyexe_builder.core.resources import FONT_FILES, asset_path, icon_path, resource_root
from pyexe_builder.core.validation import ValidationError
from pyexe_builder.core.version_info import generate_version_info, write_version_info_file


def test_resolve_python_executable_frozen_and_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    assert resolve_python_executable("/custom/python") == "/custom/python"
    assert resolve_python_executable() == sys.executable

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        shutil, "which", lambda name: "/usr/bin/python3" if name == "python3" else None
    )
    assert resolve_python_executable() == "/usr/bin/python3"

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(ValidationError):
        resolve_python_executable()


def test_version_info_prevents_code_injection(tmp_path: Path) -> None:
    malicious = VersionMetadata(
        version="2.3.4",
        company_name="Evil', ) + __import__('os').system('echo pwned') #",
        product_description="Line1\nLine2\r\nNull\x00Byte",
        copyright_text='2026 "VoxDroid" \\ Test',
    )
    spec = generate_version_info(malicious, "demo_app")
    tree = ast.parse(spec)
    assert len(tree.body) == 1
    assert isinstance(tree.body[0], ast.Expr)

    # Ensure no arbitrary call names exist outside PyInstaller VSVersionInfo structs
    allowed_calls = {
        "VSVersionInfo",
        "FixedFileInfo",
        "StringFileInfo",
        "StringTable",
        "StringStruct",
        "VarFileInfo",
        "VarStruct",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name)
            assert node.func.id in allowed_calls

    out_file = write_version_info_file(malicious, "demo_app", tmp_path)
    assert out_file.is_file()
    assert out_file.name.startswith("pyexe_version_")
    assert out_file.read_text(encoding="utf-8") == spec


def test_build_pyinstaller_command_windows_and_posix(tmp_path: Path) -> None:
    script = tmp_path / "entry.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    icon = tmp_path / "icon.ico"
    icon.write_bytes(b"ico")
    data = tmp_path / "cfg.json"
    data.write_text("{}", encoding="utf-8")
    binary = tmp_path / "lib.so"
    binary.write_bytes(b"bin")
    upx_dir = tmp_path / "upx"
    upx_dir.mkdir()
    ver_file = tmp_path / "version_info.txt"
    ver_file.write_text("# UTF-8\n", encoding="utf-8")

    cfg = BuildConfig(
        script_path=str(script),
        output_dir=str(tmp_path / "dist"),
        work_dir=str(tmp_path / "work"),
        app_name="hello_tool",
        icon_path=str(icon),
        one_file=True,
        no_console=True,
        admin_access=True,
        clean=True,
        debug_mode=DebugMode.IMPORTS,
        strip=True,
        upx=True,
        upx_dir=str(upx_dir),
        disable_windowed_traceback=True,
        hidden_imports=("sqlite3",),
        data_files=("cfg.json:config",),
        binary_files=("lib.so:libs",),
    )

    win_cmd, win_warnings = build_pyinstaller_command(
        cfg,
        python_executable="python.exe",
        platform_name="win32",
        version_file=ver_file,
    )
    # Only warning is --strip on Windows
    assert len(win_warnings) == 1
    assert "--onefile" in win_cmd
    assert "--windowed" in win_cmd
    assert "--uac-admin" in win_cmd
    assert f"--version-file={ver_file.resolve()}" in win_cmd
    assert "--debug=imports" in win_cmd
    assert "--strip" in win_cmd
    assert f"--upx-dir={upx_dir.resolve()}" in win_cmd
    assert "--clean" in win_cmd
    assert "--disable-windowed-traceback" in win_cmd
    assert "--hidden-import=sqlite3" in win_cmd
    assert f"--add-data={data.resolve()};config" in win_cmd
    assert f"--add-binary={binary.resolve()};libs" in win_cmd
    assert win_cmd[-1] == str(script.resolve())

    # POSIX onedir + console + noupx + NONE icon
    posix_cfg = BuildConfig(
        script_path=str(script),
        icon_path="NONE",
        one_file=False,
        no_console=False,
        admin_access=True,
        upx=False,
        clean=False,
        data_files=("cfg.json:config",),
    )
    linux_cmd, linux_warnings = build_pyinstaller_command(
        posix_cfg,
        python_executable="/usr/bin/python3",
        platform_name="linux",
    )
    assert "--onedir" in linux_cmd
    assert "--console" in linux_cmd
    assert "--icon=NONE" in linux_cmd
    assert "--noupx" in linux_cmd
    assert "--uac-admin" not in linux_cmd
    assert f"--add-data={data.resolve()}:config" in linux_cmd
    assert len(linux_warnings) == 1


def test_format_command_preview_posix_and_nt(monkeypatch: pytest.MonkeyPatch) -> None:
    cmd = ["python3", "-m", "PyInstaller", "--name=my app", "/tmp/hello world.py"]
    monkeypatch.setattr(os, "name", "posix")
    posix_str = format_command_preview(cmd)
    assert "'--name=my app'" in posix_str

    monkeypatch.setattr(os, "name", "nt")
    nt_str = format_command_preview(["py.exe", "-m", "PyInstaller", "", 'C:\\a "b"\\c.py'])
    assert '""' in nt_str
    assert '\\"b\\"' in nt_str


def test_resource_paths_and_meipass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = resource_root()
    assert root.is_dir()
    assert icon_path("app_icon.png").is_file()
    for font_name in FONT_FILES:
        assert asset_path("fonts", font_name).is_file()

    fake_bundle = tmp_path / "meipass"
    (fake_bundle / "pyexe_builder" / "assets").mkdir(parents=True)
    monkeypatch.setattr(sys, "_MEIPASS", str(fake_bundle), raising=False)
    assert resource_root() == fake_bundle / "pyexe_builder" / "assets"


def test_models_resources_and_command_edge_branches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert not VersionMetadata().has_any_metadata()
    assert VersionMetadata(company_name="VoxDroid").has_any_metadata()

    # Nonexistent _MEIPASS falls back to source assets
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "missing_meipass"), raising=False)
    assert resource_root().is_dir()

    # Invalid icon variant raises ValueError
    with pytest.raises(ValueError, match="Unsupported icon variant"):
        icon_path("tab_main", variant="sepia")

    # Relative icon path + missing upx_dir when upx=True
    script = tmp_path / "run.py"
    script.write_text("print(1)\n", encoding="utf-8")
    rel_icon = tmp_path / "app.ico"
    rel_icon.write_bytes(b"ico")
    cmd, _ = build_pyinstaller_command(
        BuildConfig(
            script_path=str(script),
            icon_path="app.ico",
            upx=True,
            upx_dir=str(tmp_path / "missing_upx"),
        ),
        platform_name="win32",
    )
    assert f"--icon={rel_icon.resolve()}" in cmd
    assert not any(a.startswith("--upx-dir=") for a in cmd)

    # write_version_info_file error cleanup path
    def _fail_fdopen(*_a: object, **_kw: object) -> object:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fdopen", _fail_fdopen)
    with pytest.raises(OSError, match="disk full"):
        write_version_info_file(VersionMetadata(), "demo_app", tmp_path)
