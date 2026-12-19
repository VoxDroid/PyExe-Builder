from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pyexe_builder.core.models import BuildConfig, VersionMetadata
from pyexe_builder.core.validation import (
    ValidationError,
    parse_data_entries,
    parse_hidden_imports,
    parse_requirements_file,
    parse_version_tuple,
    sanitize_app_name,
    validate_build_config,
)


def test_sanitize_app_name_valid_and_fallback() -> None:
    assert sanitize_app_name("my_app-2.0") == "my_app-2.0"
    assert sanitize_app_name("", fallback="demo_tool") == "demo_tool"


@pytest.mark.parametrize(
    "bad_name",
    [
        "",
        "   ",
        "../evil",
        "a/b",
        "a\\b",
        "foo..bar",
        "trailing.",
        "-leading-dash",
        "bad name!",
        "CON",
        "nul.exe",
        "COM1",
        "lpt9.txt",
    ],
)
def test_sanitize_app_name_rejects_unsafe(bad_name: str) -> None:
    with pytest.raises(ValidationError):
        sanitize_app_name(bad_name, fallback="")


def test_parse_version_tuple_valid_and_invalid() -> None:
    assert parse_version_tuple("") == (1, 0, 0, 0)
    assert parse_version_tuple("2") == (2, 0, 0, 0)
    assert parse_version_tuple("2.1.3") == (2, 1, 3, 0)
    assert parse_version_tuple("2.1.3.4") == (2, 1, 3, 4)

    for bad in ("v2.0", "1.2.3.4.5", "70000.0.0.0", "-1.0.0"):
        with pytest.raises(ValidationError):
            parse_version_tuple(bad)


def test_parse_hidden_imports() -> None:
    assert parse_hidden_imports(("  ", "sqlite3", "pkg.sub_mod")) == ["sqlite3", "pkg.sub_mod"]
    with pytest.raises(ValidationError):
        parse_hidden_imports(("os; rm -rf /",))


def test_parse_data_entries_and_drive_letter_safety(tmp_path: Path) -> None:
    asset = tmp_path / "data.json"
    asset.write_text("{}", encoding="utf-8")

    formatted, warnings = parse_data_entries(
        (
            "",
            "data.json:assets",
            str(asset),
            "missing.txt:assets",
            f"{asset}:../escape",
            f"{asset}:/abs/dest",
            f"{asset}:CON",
            f"{asset}:a:b",
            r"C:\nonexistent\foo.txt;dest",
        ),
        base_dir=tmp_path,
        separator=":",
    )
    assert formatted == [f"{asset.resolve()}:assets", f"{asset.resolve()}:."]
    assert len(warnings) == 6
    assert any("missing.txt" in w for w in warnings)
    assert any("Unsafe bundle destination" in w for w in warnings)
    assert any("Ambiguous separator" in w for w in warnings)

    # Windows separator support
    win_fmt, win_warn = parse_data_entries(("data.json;assets",), base_dir=tmp_path, separator=";")
    assert win_fmt == [f"{asset.resolve()};assets"]
    assert win_warn == []

    # Source path containing colon on POSIX is rejected cleanly
    if sys.platform != "win32":
        colon_file = tmp_path / "a:b.txt"
        colon_file.write_text("x", encoding="utf-8")
        _, colon_warn = parse_data_entries((str(colon_file),), base_dir=tmp_path, separator=":")
        assert len(colon_warn) == 1


def test_parse_requirements_file_strict_security(tmp_path: Path) -> None:
    assert parse_requirements_file(tmp_path / "nope.txt") == ([], [])

    req = tmp_path / "requirements.txt"
    req.write_text(
        "\n".join(
            [
                "# comment",
                "",
                "PyQt6>=6.6.0,<7.0.0",
                "requests[security]==2.32.0 # inline comment",
                "--extra-index-url https://evil.example/simple",
                "-r other.txt",
                "evil @ git+https://evil.example/repo.git",
                "evil @ https://evil.example/pkg-1.0.tar.gz",
                "../../../tmp/evil_pkg",
                ";bad_prefix",
                "bad; $(whoami)",
            ]
        ),
        encoding="utf-8",
    )
    deps, skipped = parse_requirements_file(req)
    assert deps == ["PyQt6>=6.6.0,<7.0.0", "requests[security]==2.32.0"]
    assert len(skipped) == 7

    # Non-UTF-8 file handled gracefully without crashing
    bad_utf = tmp_path / "bad_req.txt"
    bad_utf.write_bytes(b"requests>=2.0\n\xff\xfe\n")
    deps2, skipped2 = parse_requirements_file(bad_utf)
    assert deps2 == ["requests>=2.0"]
    assert len(skipped2) == 1


def test_validate_build_config_errors_and_warnings(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        validate_build_config(BuildConfig(script_path=""))

    with pytest.raises(ValidationError):
        validate_build_config(BuildConfig(script_path=str(tmp_path / "missing.py")))

    txt = tmp_path / "notes.txt"
    txt.write_text("hello", encoding="utf-8")
    with pytest.raises(ValidationError):
        validate_build_config(BuildConfig(script_path=str(txt)))

    script = tmp_path / "main.py"
    script.write_text("print('hi')\n", encoding="utf-8")

    # Existing regular file passed as output_dir or work_dir
    with pytest.raises(ValidationError):
        validate_build_config(BuildConfig(script_path=str(script), output_dir=str(txt)))
    with pytest.raises(ValidationError):
        validate_build_config(BuildConfig(script_path=str(script), work_dir=str(txt)))

    # Missing icon, missing UPX, UAC on linux, disable_windowed_traceback on linux
    warnings = validate_build_config(
        BuildConfig(
            script_path=str(script),
            icon_path="missing.ico",
            upx=True,
            upx_dir=str(tmp_path / "no_upx"),
            admin_access=True,
            disable_windowed_traceback=True,
            no_console=True,
            metadata=VersionMetadata(version="2.0.0.0"),
        ),
        platform_name="linux",
    )
    assert len(warnings) == 4

    # Unsupported icon extension + strip on win32 + disable_windowed_traceback with console
    win_warnings = validate_build_config(
        BuildConfig(
            script_path=str(script),
            icon_path=str(txt),
            strip=True,
            disable_windowed_traceback=True,
            no_console=False,
        ),
        platform_name="win32",
    )
    assert len(win_warnings) == 3

    # PNG icon on win32 and darwin gives Pillow note; NONE sentinel produces zero warnings
    png = tmp_path / "icon.png"
    png.write_bytes(b"png")
    assert (
        len(
            validate_build_config(
                BuildConfig(script_path=str(script), icon_path=str(png)), platform_name="win32"
            )
        )
        == 1
    )
    assert (
        len(
            validate_build_config(
                BuildConfig(script_path=str(script), icon_path=str(png)), platform_name="darwin"
            )
        )
        == 1
    )
    assert (
        validate_build_config(
            BuildConfig(script_path=str(script), icon_path="NONE"), platform_name="win32"
        )
        == []
    )


def test_validation_extra_edge_branches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Empty destination rejected
    from pyexe_builder.core.validation import _is_safe_bundle_dest

    assert not _is_safe_bundle_dest("")
    assert not _is_safe_bundle_dest("bad\x00name")

    # Unreadable requirements file
    req = tmp_path / "unreadable.txt"
    req.write_text("requests\n", encoding="utf-8")
    orig_read = Path.read_text

    def _boom(self: Path, *args: object, **kwargs: object) -> str:
        if self == req:
            raise OSError("permission denied")
        return orig_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _boom)
    deps, skipped = parse_requirements_file(req)
    assert deps == []
    assert len(skipped) == 1

    # Source path containing unsupported separator triggers warning (cross-platform via monkeypatch)
    clean_file = tmp_path / "normal.txt"
    clean_file.write_text("1", encoding="utf-8")
    orig_resolve = Path.resolve

    def _fake_resolve(self: Path, strict: bool = False) -> Path:
        if self.name == "normal.txt":
            return Path("/tmp/bad:path/normal.txt")
        return orig_resolve(self, strict=strict)

    orig_exists = Path.exists

    def _fake_exists(self: Path) -> bool:
        if str(self) == "/tmp/bad:path/normal.txt":
            return True
        return orig_exists(self)

    monkeypatch.setattr(Path, "resolve", _fake_resolve)
    monkeypatch.setattr(Path, "exists", _fake_exists)
    fmt, warns = parse_data_entries((str(clean_file),), base_dir=tmp_path, separator=":")
    assert fmt == []
    assert any("unsupported separator" in w for w in warns)
