from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from pyexe_builder.core.models import BuildConfig, DebugMode
from pyexe_builder.core.validation import (
    _VALID_IMAGE_EXTS,
    _VALID_SPLASH_EXTS,
    ValidationError,
    _has_valid_image_magic,
    parse_data_entries,
    parse_hidden_imports,
    parse_module_names,
    parse_runtime_hooks,
    sanitize_app_name,
    validate_build_config,
)


def resolve_python_executable(explicit: str = "") -> str:
    """Resolve a real Python interpreter, avoiding frozen-executable self-relaunch."""
    if explicit.strip():
        cleaned = explicit.strip()
        if cleaned.startswith("-") or "\x00" in cleaned or "\r" in cleaned or "\n" in cleaned:
            raise ValidationError(f"Invalid Python executable path: {cleaned!r}")
        return cleaned
    if getattr(sys, "frozen", False):
        found = shutil.which("python3") or shutil.which("python")
        if not found:
            raise ValidationError(
                "No system Python interpreter found on PATH. Install Python 3.11+ to build scripts."
            )
        return found
    return sys.executable


def build_pyinstaller_command(
    config: BuildConfig,
    *,
    python_executable: str | None = None,
    platform_name: str | None = None,
    version_file: Path | None = None,
) -> tuple[list[str], list[str]]:
    """Build a safe, deterministic PyInstaller argument list.

    Returns (argv_list, warnings). Raises ValidationError on invalid input.
    """
    target_platform = platform_name or sys.platform
    py_exe = resolve_python_executable(python_executable or "")
    warnings = validate_build_config(config, platform_name=target_platform)

    script_path = Path(config.script_path).expanduser().resolve()
    app_name = sanitize_app_name(config.app_name, fallback=script_path.stem)
    work_root = (
        Path(config.work_dir).expanduser().resolve()
        if config.work_dir.strip()
        else (script_path.parent / "build" / app_name).resolve()
    )

    cmd: list[str] = [
        py_exe,
        "-m",
        "PyInstaller",
        "--noconfirm",
        f"--name={app_name}",
        f"--specpath={work_root}",
        f"--workpath={work_root / 'work'}",
    ]

    if config.one_file:
        cmd.append("--onefile")
    else:
        cmd.append("--onedir")

    if config.no_console:
        cmd.append("--windowed")
    else:
        cmd.append("--console")

    if config.output_dir.strip():
        out_dir = Path(config.output_dir).expanduser().resolve()
        cmd.append(f"--distpath={out_dir}")

    if config.icon_path.strip():
        icon_raw = config.icon_path.strip()
        if icon_raw.upper() == "NONE":
            cmd.append("--icon=NONE")
        else:
            icon_path = Path(icon_raw).expanduser()
            if not icon_path.is_absolute():
                icon_path = (script_path.parent / icon_path).resolve()
            ext = icon_path.suffix.lower()
            if (
                icon_path.is_file()
                and ext in _VALID_IMAGE_EXTS
                and _has_valid_image_magic(icon_path, ext)
            ):
                cmd.append(f"--icon={icon_path}")

    if config.splash_image.strip() and target_platform != "darwin":
        splash_path = Path(config.splash_image.strip()).expanduser()
        if not splash_path.is_absolute():
            splash_path = (script_path.parent / splash_path).resolve()
        splash_ext = splash_path.suffix.lower()
        if (
            splash_path.is_file()
            and splash_ext in _VALID_SPLASH_EXTS
            and _has_valid_image_magic(splash_path, splash_ext)
        ):
            cmd.append(f"--splash={splash_path}")

    if version_file is not None and target_platform == "win32":
        resolved_ver = version_file.resolve()
        if not resolved_ver.is_file():
            raise ValidationError(f"Version file does not exist: {resolved_ver}")
        cmd.append(f"--version-file={resolved_ver}")

    if config.admin_access and target_platform == "win32":
        cmd.append("--uac-admin")

    if config.debug_mode != DebugMode.NONE:
        cmd.append(f"--debug={config.debug_mode.value}")

    if config.strip:
        cmd.append("--strip")

    if not config.upx:
        cmd.append("--noupx")
    elif config.upx_dir.strip():
        upx_path = Path(config.upx_dir).expanduser().resolve()
        if upx_path.is_dir():
            cmd.append(f"--upx-dir={upx_path}")

    if config.clean:
        cmd.append("--clean")

    if (
        config.disable_windowed_traceback
        and config.no_console
        and target_platform in ("win32", "darwin")
    ):
        cmd.append("--disable-windowed-traceback")

    for module_name in parse_hidden_imports(config.hidden_imports):
        cmd.append(f"--hidden-import={module_name}")

    for pkg_name in parse_module_names(config.collect_all, label="collect-all"):
        cmd.append(f"--collect-all={pkg_name}")

    for mod_name in parse_module_names(config.exclude_modules, label="exclude-module"):
        cmd.append(f"--exclude-module={mod_name}")

    hooks, hook_warnings = parse_runtime_hooks(config.runtime_hooks, base_dir=script_path.parent)
    warnings.extend(hook_warnings)
    for hook in hooks:
        cmd.append(f"--runtime-hook={hook}")

    sep = ";" if target_platform == "win32" else ":"

    binaries, binary_warnings = parse_data_entries(
        config.binary_files,
        base_dir=script_path.parent,
        separator=sep,
    )
    warnings.extend(binary_warnings)
    for binary_entry in binaries:
        cmd.append(f"--add-binary={binary_entry}")

    data_entries, data_warnings = parse_data_entries(
        config.data_files,
        base_dir=script_path.parent,
        separator=sep,
    )
    warnings.extend(data_warnings)
    for data_entry in data_entries:
        cmd.append(f"--add-data={data_entry}")

    cmd.append(str(script_path))
    return cmd, warnings


def format_command_preview(cmd: Sequence[str]) -> str:
    """Format a command argv list for safe human-readable display and copy-paste."""
    if os.name == "nt":
        return subprocess.list2cmdline(list(cmd))
    return shlex.join(cmd)
