"""Versioned JSON build profile serialization and validation."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pyexe_builder.core.models import BuildConfig, DebugMode, VersionMetadata
from pyexe_builder.core.validation import ValidationError, _safe_resolve

PROFILE_SCHEMA_VERSION = 1
MAX_PROFILE_BYTES = 1024 * 1024
MAX_LIST_ITEMS = 500

_ALLOWED_TOP_KEYS = frozenset(
    {
        "schema_version",
        "script_path",
        "app_name",
        "output_dir",
        "work_dir",
        "icon_path",
        "one_file",
        "no_console",
        "admin_access",
        "auto_deps",
        "metadata",
        "hidden_imports",
        "collect_all",
        "exclude_modules",
        "binary_files",
        "data_files",
        "runtime_hooks",
        "splash_image",
        "debug_mode",
        "strip",
        "upx",
        "upx_dir",
        "clean",
        "disable_windowed_traceback",
    }
)
_ALLOWED_META_KEYS = frozenset(
    {
        "company_name",
        "version",
        "copyright_text",
        "trademark",
        "product_name",
        "product_description",
    }
)


def _expect_str(data: dict[str, Any], key: str, default: str = "") -> str:
    val = data.get(key, default)
    if not isinstance(val, str):
        raise ValidationError(f"Profile field {key!r} must be a string.")
    if "\x00" in val:
        raise ValidationError(f"Profile field {key!r} contains an invalid null byte.")
    return val


def _expect_bool(data: dict[str, Any], key: str, default: bool = False) -> bool:
    val = data.get(key, default)
    if not isinstance(val, bool):
        raise ValidationError(f"Profile field {key!r} must be a boolean.")
    return val


def _expect_str_tuple(data: dict[str, Any], key: str) -> tuple[str, ...]:
    val = data.get(key, [])
    if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
        raise ValidationError(f"Profile field {key!r} must be a list of strings.")
    if len(val) > MAX_LIST_ITEMS:
        raise ValidationError(f"Profile field {key!r} exceeds maximum of {MAX_LIST_ITEMS} items.")
    if any("\x00" in item for item in val):
        raise ValidationError(f"Profile field {key!r} contains an invalid null byte.")
    return tuple(val)


def _resolve_relative_field(raw: str, base_dir: Path, *, allow_none: bool = False) -> str:
    cleaned = raw.strip()
    if not cleaned:
        return ""
    if allow_none and cleaned.upper() == "NONE":
        return "NONE"
    candidate = Path(cleaned).expanduser()
    if candidate.is_absolute():
        return cleaned
    return str((base_dir / candidate).resolve())


def serialize_build_config(config: BuildConfig) -> dict[str, Any]:
    """Serialize a BuildConfig into a versioned, JSON-safe dictionary."""
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "script_path": config.script_path,
        "app_name": config.app_name,
        "output_dir": config.output_dir,
        "work_dir": config.work_dir,
        "icon_path": config.icon_path,
        "one_file": config.one_file,
        "no_console": config.no_console,
        "admin_access": config.admin_access,
        "auto_deps": config.auto_deps,
        "metadata": {
            "company_name": config.metadata.company_name,
            "version": config.metadata.version,
            "copyright_text": config.metadata.copyright_text,
            "trademark": config.metadata.trademark,
            "product_name": config.metadata.product_name,
            "product_description": config.metadata.product_description,
        },
        "hidden_imports": list(config.hidden_imports),
        "collect_all": list(config.collect_all),
        "exclude_modules": list(config.exclude_modules),
        "binary_files": list(config.binary_files),
        "data_files": list(config.data_files),
        "runtime_hooks": list(config.runtime_hooks),
        "splash_image": config.splash_image,
        "debug_mode": config.debug_mode.value,
        "strip": config.strip,
        "upx": config.upx,
        "upx_dir": config.upx_dir,
        "clean": config.clean,
        "disable_windowed_traceback": config.disable_windowed_traceback,
    }


def deserialize_build_config(payload: object, *, base_dir: Path | None = None) -> BuildConfig:
    """Validate and deserialize a JSON dictionary into a BuildConfig."""
    if not isinstance(payload, dict):
        raise ValidationError("Build profile must be a JSON object.")

    unknown_top = sorted(set(payload.keys()) - _ALLOWED_TOP_KEYS)
    if unknown_top:
        raise ValidationError(f"Unknown profile field(s): {', '.join(unknown_top)}")

    version = payload.get("schema_version", PROFILE_SCHEMA_VERSION)
    if type(version) is not int or version != PROFILE_SCHEMA_VERSION:
        raise ValidationError(f"Unsupported build profile schema_version: {version!r}")

    meta_raw = payload.get("metadata", {})
    if not isinstance(meta_raw, dict):
        raise ValidationError("Profile field 'metadata' must be a JSON object.")

    unknown_meta = sorted(set(meta_raw.keys()) - _ALLOWED_META_KEYS)
    if unknown_meta:
        raise ValidationError(f"Unknown metadata field(s): {', '.join(unknown_meta)}")

    debug_raw = _expect_str(payload, "debug_mode", DebugMode.NONE.value)
    try:
        debug_mode = DebugMode(debug_raw)
    except ValueError as exc:
        raise ValidationError(f"Unsupported debug_mode in profile: {debug_raw!r}") from exc

    script_path = _expect_str(payload, "script_path", "")
    output_dir = _expect_str(payload, "output_dir", "")
    work_dir = _expect_str(payload, "work_dir", "")
    icon_path = _expect_str(payload, "icon_path", "")
    splash_image = _expect_str(payload, "splash_image", "")
    upx_dir = _expect_str(payload, "upx_dir", "")
    runtime_hooks = _expect_str_tuple(payload, "runtime_hooks")

    if base_dir is not None:
        script_path = _resolve_relative_field(script_path, base_dir)
        output_dir = _resolve_relative_field(output_dir, base_dir)
        work_dir = _resolve_relative_field(work_dir, base_dir)
        icon_path = _resolve_relative_field(icon_path, base_dir, allow_none=True)
        splash_image = _resolve_relative_field(splash_image, base_dir)
        upx_dir = _resolve_relative_field(upx_dir, base_dir)
        runtime_hooks = tuple(_resolve_relative_field(h, base_dir) for h in runtime_hooks)

    return BuildConfig(
        script_path=script_path,
        app_name=_expect_str(payload, "app_name", "app"),
        output_dir=output_dir,
        work_dir=work_dir,
        icon_path=icon_path,
        one_file=_expect_bool(payload, "one_file", True),
        no_console=_expect_bool(payload, "no_console", False),
        admin_access=_expect_bool(payload, "admin_access", False),
        auto_deps=_expect_bool(payload, "auto_deps", False),
        metadata=VersionMetadata(
            company_name=_expect_str(meta_raw, "company_name", ""),
            version=_expect_str(meta_raw, "version", "1.0.0.0"),
            copyright_text=_expect_str(meta_raw, "copyright_text", ""),
            trademark=_expect_str(meta_raw, "trademark", ""),
            product_name=_expect_str(meta_raw, "product_name", ""),
            product_description=_expect_str(meta_raw, "product_description", ""),
        ),
        hidden_imports=_expect_str_tuple(payload, "hidden_imports"),
        collect_all=_expect_str_tuple(payload, "collect_all"),
        exclude_modules=_expect_str_tuple(payload, "exclude_modules"),
        binary_files=_expect_str_tuple(payload, "binary_files"),
        data_files=_expect_str_tuple(payload, "data_files"),
        runtime_hooks=runtime_hooks,
        splash_image=splash_image,
        debug_mode=debug_mode,
        strip=_expect_bool(payload, "strip", False),
        upx=_expect_bool(payload, "upx", False),
        upx_dir=upx_dir,
        clean=_expect_bool(payload, "clean", False),
        disable_windowed_traceback=_expect_bool(payload, "disable_windowed_traceback", False),
    )


def save_profile(config: BuildConfig, path: Path) -> Path:
    """Save a BuildConfig atomically as formatted UTF-8 JSON."""
    raw_target = Path(str(path)).expanduser()
    if raw_target.is_symlink():
        raise ValidationError(f"Refusing to overwrite symlink profile path: {raw_target}")
    target = _safe_resolve(str(path), base_dir=None, label="Profile path")
    serialized = json.dumps(serialize_build_config(config), indent=2, ensure_ascii=False) + "\n"
    tmp_path: Path | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".pyexe_profile_",
            suffix=".tmp",
            dir=str(target.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            handle = os.fdopen(fd, "w", encoding="utf-8")
        except Exception:
            os.close(fd)
            raise
        with handle:
            handle.write(serialized)
        os.replace(tmp_path, target)
        tmp_path = None
    except OSError as exc:
        raise ValidationError(f"Could not save build profile: {exc}") from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    return target


def load_profile(path: Path) -> BuildConfig:
    """Load and validate a BuildConfig from a JSON profile file."""
    target = _safe_resolve(str(path), base_dir=None, label="Profile path")
    if not target.is_file():
        raise ValidationError(f"Build profile not found: {target}")
    try:
        if target.stat().st_size > MAX_PROFILE_BYTES:
            raise ValidationError(f"Build profile exceeds {MAX_PROFILE_BYTES} bytes: {target}")
        raw_text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValidationError(f"Could not read build profile: {exc}") from exc
    try:
        parsed = json.loads(raw_text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValidationError(f"Invalid JSON in build profile: {exc}") from exc
    return deserialize_build_config(parsed, base_dir=target.parent)
