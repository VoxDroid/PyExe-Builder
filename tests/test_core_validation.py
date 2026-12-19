from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pyexe_builder.core.models import BuildConfig, VersionMetadata
from pyexe_builder.core.validation import (
    _MAX_REQUIREMENTS_BYTES,
    ValidationError,
    _ensure_safe_path_str,
    _has_valid_image_magic,
    _is_safe_bundle_dest,
    _safe_resolve,
    is_safe_package_spec,
    parse_data_entries,
    parse_hidden_imports,
    parse_requirements_file,
    parse_runtime_hooks,
    parse_version_tuple,
    sanitize_app_name,
    validate_build_config,
)

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def test_sanitize_app_name_valid_and_fallback() -> None:
    assert sanitize_app_name("my_app-2.0") == "my_app-2.0"
    assert sanitize_app_name("", fallback="demo_tool") == "demo_tool"


@pytest.mark.parametrize(
    "bad_name",
    [
        "",
        "   ",
        "bad\x00name",
        "../evil",
        "a/b",
        "a\\b",
        "foo..bar",
        "trailing.",
        "-leading-dash",
        "bad name!",
        "CON",
        "CONIN$",
        "CONOUT$",
        "nul.exe",
        "COM0",
        "COM1",
        "lpt0",
        "lpt9.txt",
    ],
)
def test_sanitize_app_name_rejects_unsafe(bad_name: str) -> None:
    with pytest.raises(ValidationError):
        sanitize_app_name(bad_name, fallback="")


def test_safe_path_and_magic_header_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="control characters"):
        _ensure_safe_path_str("a\x00b", "Path")
    with pytest.raises(ValidationError, match="UNC path"):
        _ensure_safe_path_str(r"\\server\share\file.py", "Path")
    with pytest.raises(ValidationError, match="UNC path"):
        _ensure_safe_path_str("//server/share/file.py", "Path")

    # _safe_resolve catches OSError/RuntimeError
    monkeypatch.setattr(
        Path, "resolve", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("symlink loop"))
    )
    with pytest.raises(ValidationError, match="symlink loop"):
        _safe_resolve("loop.py", base_dir=tmp_path, label="Script")
    monkeypatch.undo()

    # All supported image magic formats + unknown ext + unreadable file
    samples = {
        ".png": b"\x89PNG\r\n\x1a\n0000",
        ".ico": b"\x00\x00\x01\x000000",
        ".icns": b"icns0000",
        ".jpg": b"\xff\xd8\xff\xe0",
        ".jpeg": b"\xff\xd8\xff\xe1",
        ".bmp": b"BM0000",
        ".gif": b"GIF89a0000",
        ".webp": b"RIFF0000WEBP",
    }
    for ext, header in samples.items():
        f = tmp_path / f"img{ext}"
        f.write_bytes(header)
        assert _has_valid_image_magic(f, ext) is True

    unknown = tmp_path / "img.tiff"
    unknown.write_bytes(b"II*\x00")
    assert _has_valid_image_magic(unknown, ".tiff") is False
    assert _has_valid_image_magic(tmp_path / "does_not_exist.png", ".png") is False


def test_is_safe_package_spec_edges() -> None:
    assert is_safe_package_spec("PyQt6>=6.6.0")
    assert not is_safe_package_spec("")
    assert not is_safe_package_spec("a" * 300)
    assert not is_safe_package_spec("pkg\x00name")
    assert not is_safe_package_spec("--flag")


def test_parse_version_tuple_valid_and_invalid() -> None:
    assert parse_version_tuple("") == (1, 0, 0, 0)
    assert parse_version_tuple("2") == (2, 0, 0, 0)
    assert parse_version_tuple("2.1.3") == (2, 1, 3, 0)
    assert parse_version_tuple("2.1.3.4") == (2, 1, 3, 4)

    for bad in ("v2.0", "1.2.3.4.5", "70000.0.0.0", "-1.0.0", "\u0661.0.0"):
        with pytest.raises(ValidationError):
            parse_version_tuple(bad)


def test_parse_hidden_imports_dedup_and_control_chars() -> None:
    assert parse_hidden_imports(("  ", "sqlite3", "sqlite3", "pkg.sub_mod")) == [
        "sqlite3",
        "pkg.sub_mod",
    ]
    with pytest.raises(ValidationError):
        parse_hidden_imports(("os; rm -rf /",))
    with pytest.raises(ValidationError):
        parse_hidden_imports(("bad\x00mod",))


def test_parse_runtime_hooks(tmp_path: Path) -> None:
    good = tmp_path / "hook.py"
    good.write_text("# ok\n", encoding="utf-8")
    non_py = tmp_path / "hook.txt"
    non_py.write_text("txt\n", encoding="utf-8")

    hooks, warns = parse_runtime_hooks(
        ("", "hook.py", "hook.py", "missing.py", "hook.txt", r"\\unc\share\h.py"),
        base_dir=tmp_path,
    )
    assert hooks == [str(good.resolve())]
    assert len(warns) == 3
    assert any("not found" in w for w in warns)
    assert any("must be a .py file" in w for w in warns)
    assert any("Invalid runtime hook path" in w for w in warns)


def test_parse_data_entries_and_drive_letter_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asset = tmp_path / "data.json"
    asset.write_text("{}", encoding="utf-8")
    semi_file = tmp_path / "semi;name.txt"
    semi_file.write_text("x", encoding="utf-8")

    formatted, warnings = parse_data_entries(
        (
            "",
            "bad\x00entry",
            ":dest_only",
            "data.json:assets",
            "data.json:assets",
            str(asset),
            "semi;name.txt",
            str(semi_file),
            "missing.txt:assets",
            r"\\unc\share\x.txt:assets",
            f"{asset}:../escape",
            f"{asset}:/abs/dest",
            f"{asset}:CON",
            f"{asset}:bad*dest",
            f"{asset}:a:b",
            r"C:\nonexistent\foo.txt;dest",
        ),
        base_dir=tmp_path,
        separator=":",
    )
    assert formatted == [
        f"{asset.resolve()}:assets",
        f"{asset.resolve()}:.",
        f"{semi_file.resolve()}:.",
    ]
    assert any("control character" in w for w in warnings)
    assert any("Missing source path" in w for w in warnings)
    assert any("Invalid bundle source path" in w for w in warnings)
    assert any("missing.txt" in w for w in warnings)
    assert any("Unsafe bundle destination" in w for w in warnings)
    assert any("Ambiguous separator" in w for w in warnings)

    # _split_source_dest OSError branch when checking literal_path.exists()
    orig_exists = Path.exists

    def _oserr_exists(self: Path) -> bool:
        if "boom;file" in str(self):
            raise OSError("stat failed")
        return orig_exists(self)

    monkeypatch.setattr(Path, "exists", _oserr_exists)
    _, oserr_warns = parse_data_entries(("boom;file",), base_dir=tmp_path, separator=":")
    assert len(oserr_warns) == 1
    monkeypatch.undo()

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

    oversized = tmp_path / "huge_req.txt"
    oversized.write_bytes(b"a" * (_MAX_REQUIREMENTS_BYTES + 1))
    deps_big, skipped_big = parse_requirements_file(oversized)
    assert deps_big == []
    assert any("exceeds size limit" in s for s in skipped_big)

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
    png.write_bytes(_PNG_MAGIC)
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
            BuildConfig(script_path=str(script), icon_path=str(png)), platform_name="linux"
        )
        == []
    )
    assert (
        validate_build_config(
            BuildConfig(script_path=str(script), icon_path="NONE"), platform_name="win32"
        )
        == []
    )

    # Splash image validation branches: darwin, missing, bad ext, bad magic, valid
    assert len(
        validate_build_config(
            BuildConfig(script_path=str(script), splash_image=str(png)), platform_name="darwin"
        )
    ) == 1
    assert len(
        validate_build_config(
            BuildConfig(script_path=str(script), splash_image="missing.png"), platform_name="linux"
        )
    ) == 1
    assert len(
        validate_build_config(
            BuildConfig(script_path=str(script), splash_image=str(txt)), platform_name="linux"
        )
    ) == 1
    bad_splash = tmp_path / "bad.png"
    bad_splash.write_bytes(b"bad")
    assert len(
        validate_build_config(
            BuildConfig(script_path=str(script), splash_image=str(bad_splash)),
            platform_name="linux",
        )
    ) == 1
    assert (
        validate_build_config(
            BuildConfig(script_path=str(script), splash_image=str(png)), platform_name="linux"
        )
        == []
    )


def test_validation_extra_edge_branches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert not _is_safe_bundle_dest("")
    assert not _is_safe_bundle_dest("bad\x00name")
    assert not _is_safe_bundle_dest("C:rel")
    assert not _is_safe_bundle_dest("bad*char")
    assert not _is_safe_bundle_dest("trailing.")

    # Unreadable requirements file
    req = tmp_path / "unreadable.txt"
    req.write_text("requests\n", encoding="utf-8")
    orig_read = Path.read_text

    def _boom(self: Path, encoding: str | None = None, errors: str | None = None) -> str:
        if self == req:
            raise OSError("permission denied")
        return orig_read(self, encoding=encoding, errors=errors)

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
        if "bad:path" in str(self):
            return True
        return orig_exists(self)

    monkeypatch.setattr(Path, "resolve", _fake_resolve)
    monkeypatch.setattr(Path, "exists", _fake_exists)
    fmt, warns = parse_data_entries((str(clean_file),), base_dir=tmp_path, separator=":")
    assert fmt == []
    assert any("unsupported separator" in w for w in warns)
