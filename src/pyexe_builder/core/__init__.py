"""Core non-UI build engine for PyExe-Builder."""

from __future__ import annotations

from pyexe_builder.core.cli import run_cli
from pyexe_builder.core.command import build_pyinstaller_command, format_command_preview
from pyexe_builder.core.models import (
    BuildConfig,
    BuildResult,
    BuildStatus,
    DebugMode,
    VersionMetadata,
)
from pyexe_builder.core.profiles import (
    deserialize_build_config,
    load_profile,
    save_profile,
    serialize_build_config,
)
from pyexe_builder.core.resources import (
    FONT_FILES,
    ICON_NAMES,
    asset_path,
    icon_path,
    resource_root,
)
from pyexe_builder.core.runner import (
    SubprocessBuildRunner,
    install_requirements_subprocess,
)
from pyexe_builder.core.validation import (
    ValidationError,
    is_safe_package_spec,
    parse_data_entries,
    parse_requirements_file,
    parse_version_tuple,
    sanitize_app_name,
    validate_build_config,
)
from pyexe_builder.core.version_info import (
    generate_version_info,
    write_version_info_file,
)

__all__ = [
    "BuildConfig",
    "BuildResult",
    "BuildStatus",
    "DebugMode",
    "FONT_FILES",
    "ICON_NAMES",
    "SubprocessBuildRunner",
    "ValidationError",
    "VersionMetadata",
    "asset_path",
    "build_pyinstaller_command",
    "deserialize_build_config",
    "format_command_preview",
    "generate_version_info",
    "icon_path",
    "install_requirements_subprocess",
    "is_safe_package_spec",
    "load_profile",
    "parse_data_entries",
    "parse_requirements_file",
    "parse_version_tuple",
    "resource_root",
    "run_cli",
    "sanitize_app_name",
    "save_profile",
    "serialize_build_config",
    "validate_build_config",
    "write_version_info_file",
]
