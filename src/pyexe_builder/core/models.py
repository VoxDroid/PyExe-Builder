"""Typed data models for PyExe-Builder configuration and execution results."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class DebugMode(StrEnum):
    """Supported PyInstaller 6+ --debug modes."""

    NONE = "none"
    ALL = "all"
    IMPORTS = "imports"
    BOOTLOADER = "bootloader"
    NOARCHIVE = "noarchive"


class BuildStatus(StrEnum):
    """Terminal state of a build run."""

    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class VersionMetadata:
    """Windows VSVersionInfo metadata fields."""

    company_name: str = ""
    version: str = "1.0.0.0"
    copyright_text: str = ""
    trademark: str = ""
    product_name: str = ""
    product_description: str = ""

    def has_any_metadata(self) -> bool:
        return any(
            (
                self.company_name.strip(),
                self.copyright_text.strip(),
                self.trademark.strip(),
                self.product_name.strip(),
                self.product_description.strip(),
                self.version.strip() not in ("", "1.0.0.0"),
            )
        )


@dataclass(frozen=True)
class BuildConfig:
    """Validated configuration for a PyInstaller build invocation."""

    script_path: str
    app_name: str = "app"
    output_dir: str = ""
    work_dir: str = ""
    icon_path: str = ""
    one_file: bool = True
    no_console: bool = False
    admin_access: bool = False
    auto_deps: bool = False
    metadata: VersionMetadata = field(default_factory=VersionMetadata)
    hidden_imports: tuple[str, ...] = ()
    collect_all: tuple[str, ...] = ()
    exclude_modules: tuple[str, ...] = ()
    binary_files: tuple[str, ...] = ()
    data_files: tuple[str, ...] = ()
    runtime_hooks: tuple[str, ...] = ()
    splash_image: str = ""
    debug_mode: DebugMode = DebugMode.NONE
    strip: bool = False
    upx: bool = False
    upx_dir: str = ""
    clean: bool = False
    disable_windowed_traceback: bool = False


@dataclass(frozen=True)
class BuildResult:
    """Outcome of a PyInstaller subprocess execution."""

    status: BuildStatus
    return_code: int
    command: tuple[str, ...]
    output_dir: Path | None = None
    error_message: str = ""
    duration_seconds: float = 0.0
