from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from pyexe_builder.core.models import BuildConfig, DebugMode, VersionMetadata
from pyexe_builder.core.profiles import (
    MAX_PROFILE_BYTES,
    PROFILE_SCHEMA_VERSION,
    deserialize_build_config,
    load_profile,
    save_profile,
    serialize_build_config,
)
from pyexe_builder.core.validation import ValidationError


def test_profile_roundtrip_and_relative_resolution(tmp_path: Path) -> None:
    profile_dir = tmp_path / "profiles"
    profile_dir.mkdir()
    script = profile_dir / "app.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    hook = profile_dir / "hooks" / "env.py"
    hook.parent.mkdir()
    hook.write_text("# hook\n", encoding="utf-8")

    cfg = BuildConfig(
        script_path="app.py",
        app_name="demo_app",
        output_dir="dist_out",
        work_dir="work_out",
        icon_path="none",
        one_file=False,
        no_console=True,
        admin_access=True,
        auto_deps=True,
        metadata=VersionMetadata(
            company_name="VoxDroid",
            version="2.1.0.0",
            copyright_text="2026 VoxDroid",
            trademark="PyExe",
            product_name="Demo App",
            product_description="Precision tool",
        ),
        hidden_imports=("sqlite3",),
        collect_all=("certifi",),
        exclude_modules=("tkinter",),
        binary_files=("bin.dll:libs",),
        data_files=("cfg.json:assets",),
        runtime_hooks=("hooks/env.py",),
        splash_image="splash.png",
        debug_mode=DebugMode.IMPORTS,
        strip=True,
        upx=True,
        upx_dir="upx_bin",
        clean=True,
        disable_windowed_traceback=True,
    )

    profile_file = profile_dir / "build.json"
    saved = save_profile(cfg, profile_file)
    assert saved == profile_file.resolve()
    assert saved.is_file()

    loaded = load_profile(profile_file)
    assert loaded.script_path == str(script.resolve())
    assert loaded.output_dir == str((profile_dir / "dist_out").resolve())
    assert loaded.work_dir == str((profile_dir / "work_out").resolve())
    assert loaded.icon_path == "NONE"
    assert loaded.splash_image == str((profile_dir / "splash.png").resolve())
    assert loaded.upx_dir == str((profile_dir / "upx_bin").resolve())
    assert loaded.runtime_hooks == (str(hook.resolve()),)
    assert loaded.metadata.trademark == "PyExe"
    assert loaded.metadata.product_name == "Demo App"
    assert loaded.debug_mode == DebugMode.IMPORTS

    # Absolute paths and empty paths remain untouched when base_dir is supplied
    abs_payload = serialize_build_config(
        BuildConfig(
            script_path=str(script.resolve()),
            output_dir="",
            icon_path=str((profile_dir / "icon.ico").resolve()),
        )
    )
    loaded_abs = deserialize_build_config(abs_payload, base_dir=profile_dir)
    assert loaded_abs.script_path == str(script.resolve())
    assert loaded_abs.output_dir == ""
    assert loaded_abs.icon_path == str((profile_dir / "icon.ico").resolve())

    # Without base_dir, relative fields stay as-is
    rel_loaded = deserialize_build_config(serialize_build_config(cfg))
    assert rel_loaded.script_path == "app.py"


def test_deserialize_build_config_rejects_invalid_payloads() -> None:
    with pytest.raises(ValidationError, match="JSON object"):
        deserialize_build_config(["not", "a", "dict"])

    with pytest.raises(ValidationError, match="Unknown profile field"):
        deserialize_build_config({"schema_version": PROFILE_SCHEMA_VERSION, "evil": 1})

    # bool is a subclass of int in Python; must be rejected
    for bad_ver in (True, 2, "1", None):
        with pytest.raises(ValidationError, match="schema_version"):
            deserialize_build_config({"schema_version": bad_ver})

    with pytest.raises(ValidationError, match="metadata"):
        deserialize_build_config({"schema_version": 1, "metadata": "bad"})

    with pytest.raises(ValidationError, match="Unknown metadata field"):
        deserialize_build_config({"schema_version": 1, "metadata": {"extra": "x"}})

    with pytest.raises(ValidationError, match="debug_mode"):
        deserialize_build_config({"schema_version": 1, "debug_mode": "invalid"})

    with pytest.raises(ValidationError, match="must be a string"):
        deserialize_build_config({"schema_version": 1, "app_name": 123})

    with pytest.raises(ValidationError, match="null byte"):
        deserialize_build_config({"schema_version": 1, "app_name": "bad\x00name"})

    with pytest.raises(ValidationError, match="must be a boolean"):
        deserialize_build_config({"schema_version": 1, "one_file": "yes"})

    with pytest.raises(ValidationError, match="list of strings"):
        deserialize_build_config({"schema_version": 1, "hidden_imports": "sqlite3"})

    with pytest.raises(ValidationError, match="list of strings"):
        deserialize_build_config({"schema_version": 1, "hidden_imports": [123]})

    with pytest.raises(ValidationError, match="null byte"):
        deserialize_build_config({"schema_version": 1, "hidden_imports": ["bad\x00mod"]})


def test_load_and_save_profile_error_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="not found"):
        load_profile(tmp_path / "missing.json")

    oversized = tmp_path / "huge.json"
    oversized.write_bytes(b" " * (MAX_PROFILE_BYTES + 1))
    with pytest.raises(ValidationError, match="exceeds"):
        load_profile(oversized)

    bad_utf8 = tmp_path / "bad_utf8.json"
    bad_utf8.write_bytes(b"\xff\xfe\xfd")
    with pytest.raises(ValidationError, match="Could not read"):
        load_profile(bad_utf8)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="Invalid JSON"):
        load_profile(bad_json)

    # RecursionError during json.loads
    monkeypatch.setattr(json, "loads", lambda _s: (_ for _ in ()).throw(RecursionError("deep")))
    good_json = tmp_path / "valid.json"
    good_json.write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError, match="Invalid JSON"):
        load_profile(good_json)

    # save_profile atomic failure cleans up temp file
    monkeypatch.setattr(os, "replace", lambda _s, _d: (_ for _ in ()).throw(OSError("denied")))
    with pytest.raises(ValidationError, match="Could not save"):
        save_profile(BuildConfig(script_path=""), tmp_path / "out.json")
    assert not list(tmp_path.glob(".pyexe_profile_*.tmp"))

    # save_profile failure before mkstemp (tmp_path is None)
    monkeypatch.setattr(
        Path,
        "mkdir",
        lambda *_a, **_kw: (_ for _ in ()).throw(OSError("ro fs")),
    )
    with pytest.raises(ValidationError, match="Could not save"):
        save_profile(BuildConfig(script_path=""), tmp_path / "sub" / "out.json")


def test_profile_rejects_excessive_list_items() -> None:
    from pyexe_builder.core.profiles import MAX_LIST_ITEMS

    with pytest.raises(ValidationError, match="exceeds maximum"):
        deserialize_build_config({"hidden_imports": ["mod"] * (MAX_LIST_ITEMS + 1)})


def test_save_profile_rejects_symlink_and_fdopen_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    target = tmp_path / "real.json"
    target.write_text("{}", encoding="utf-8")
    link = tmp_path / "link.json"
    try:
        link.symlink_to(target)
    except OSError:
        monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "link.json")

    with pytest.raises(ValidationError, match="symlink"):
        save_profile(BuildConfig(script_path=""), link)

    def boom_fdopen(_fd: int, *_args: object, **_kwargs: object) -> object:
        raise OSError("fdopen failed")

    monkeypatch.setattr(os, "fdopen", boom_fdopen)
    with pytest.raises(ValidationError, match="Could not save build profile"):
        save_profile(BuildConfig(script_path=""), tmp_path / "fdopen_fail.json")
