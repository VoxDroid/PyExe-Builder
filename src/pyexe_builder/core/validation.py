from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from pyexe_builder.core.models import BuildConfig


class ValidationError(ValueError):
    """Raised when a build configuration contains invalid or unsafe inputs."""


_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
_APP_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SAFE_PACKAGE_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_.\-\[\],=<>!~;\s+]*[A-Za-z0-9\]])?$")
_VERSION_PATTERN = re.compile(r"^\d{1,5}(?:\.\d{1,5}){0,3}$")
_HIDDEN_IMPORT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")
_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:[/\\]")
_VALID_IMAGE_EXTS = frozenset({".ico", ".icns", ".png", ".jpg", ".jpeg", ".bmp", ".webp"})


def sanitize_app_name(raw_name: str, fallback: str = "app") -> str:
    """Validate and return a safe executable name across Windows, macOS, and Linux."""
    candidate = raw_name.strip() or fallback.strip()
    if not candidate:
        raise ValidationError("Application name cannot be empty.")
    if ".." in candidate or "/" in candidate or "\\" in candidate:
        raise ValidationError(f"Application name contains invalid path characters: {candidate!r}")
    if candidate.endswith("."):
        raise ValidationError(f"Application name cannot end with a dot: {candidate!r}")
    if not _APP_NAME_PATTERN.match(candidate):
        raise ValidationError(
            "Application name must start with an alphanumeric character and contain only "
            f"letters, numbers, dots, underscores, or hyphens: {candidate!r}"
        )
    stem = candidate.split(".")[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        raise ValidationError(
            f"Application name uses a reserved Windows device name: {candidate!r}"
        )
    return candidate


def parse_version_tuple(version_str: str) -> tuple[int, int, int, int]:
    """Parse a semantic/Windows version string into a 4-integer tuple (max 65535 per part)."""
    cleaned = version_str.strip() or "1.0.0.0"
    if not _VERSION_PATTERN.match(cleaned):
        raise ValidationError(
            f"Version must contain 1 to 4 dot-separated non-negative integers: {version_str!r}"
        )
    parts = [int(segment) for segment in cleaned.split(".")]
    if any(part > 65535 for part in parts):
        raise ValidationError(f"Version components must be <= 65535: {version_str!r}")
    while len(parts) < 4:
        parts.append(0)
    return (parts[0], parts[1], parts[2], parts[3])


def parse_hidden_imports(entries: tuple[str, ...]) -> list[str]:
    """Validate dotted Python module names for --hidden-import."""
    validated: list[str] = []
    for raw in entries:
        item = raw.strip()
        if not item:
            continue
        if not _HIDDEN_IMPORT_PATTERN.match(item):
            raise ValidationError(f"Invalid hidden import module name: {item!r}")
        validated.append(item)
    return validated


def _split_source_dest(item: str, separator: str) -> tuple[str, str, bool]:
    """Split a PyInstaller SOURCE<sep>DEST entry without breaking Windows drive letters.

    Returns (source_raw, dest_raw, had_ambiguous_extra_sep).
    """
    start_idx = 2 if _DRIVE_PREFIX_RE.match(item) else 0
    rest = item[start_idx:]
    sep_positions = [i for i, ch in enumerate(rest) if ch in (":", ";")]
    if not sep_positions:
        return item, ".", False
    # Prefer the target separator if present; otherwise split on the last separator
    target_positions = [i for i in sep_positions if rest[i] == separator]
    if len(sep_positions) > 1:
        return item, ".", True
    split_pos = target_positions[0] if target_positions else sep_positions[0]
    src_raw = item[: start_idx + split_pos].strip()
    dest_raw = rest[split_pos + 1 :].strip() or "."
    return src_raw, dest_raw, False


def _is_safe_bundle_dest(dest: str) -> bool:
    """Ensure PyInstaller bundle destination is relative and free of traversal or reserved names."""
    if not dest or "\x00" in dest:
        return False
    if dest == ".":
        return True
    if dest.startswith(("/", "\\")) or _DRIVE_PREFIX_RE.match(dest):
        return False
    normalized = dest.replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]
    for part in parts:
        if part == "..":
            return False
        if part.split(".")[0].upper() in _WINDOWS_RESERVED_NAMES:
            return False
    return True


def parse_data_entries(
    entries: tuple[str, ...],
    base_dir: Path,
    separator: str | None = None,
) -> tuple[list[str], list[str]]:
    """Resolve and validate --add-data / --add-binary entries.

    Returns (formatted_entries, warnings).
    """
    sep = separator if separator is not None else os.pathsep
    formatted: list[str] = []
    warnings: list[str] = []

    for raw in entries:
        item = raw.strip()
        if not item:
            continue
        src_raw, dest, ambiguous = _split_source_dest(item, sep)
        if ambiguous:
            warnings.append(f"Ambiguous separator in bundle entry, skipped: {item}")
            continue
        if not _is_safe_bundle_dest(dest):
            warnings.append(f"Unsafe bundle destination path, skipped: {item}")
            continue

        src_path = Path(src_raw)
        if not src_path.is_absolute():
            src_path = (base_dir / src_path).resolve()
        else:
            src_path = src_path.resolve()

        if not src_path.exists():
            warnings.append(f"Path not found, skipped: {src_path}")
            continue

        # Reject resolved source paths containing the target separator
        src_str = str(src_path)
        check_part = src_str[2:] if _DRIVE_PREFIX_RE.match(src_str) else src_str
        if sep in check_part or ":" in check_part:
            warnings.append(
                f"Source path contains unsupported separator character, skipped: {src_path}"
            )
            continue

        formatted.append(f"{src_str}{sep}{dest}")

    return formatted, warnings


def parse_requirements_file(req_path: Path) -> tuple[list[str], list[str]]:
    """Parse safe PyPI requirement specifiers from a requirements.txt file.

    Skips comments, blank lines, pip flags (leading '-'), and direct URLs/VCS/local paths.
    Returns (safe_dependencies, skipped_lines).
    """
    if not req_path.is_file():
        return [], []

    deps: list[str] = []
    skipped: list[str] = []
    try:
        raw_text = req_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], [f"Unreadable requirements file: {req_path}"]

    for raw_line in raw_text.splitlines():
        # Strip full-line or whitespace-preceded comments only
        line = re.split(r"(?:^|\s)#", raw_line, maxsplit=1)[0].strip()
        if not line:
            continue
        if line.startswith("-") or "://" in line or "@" in line or "/" in line or "\\" in line:
            skipped.append(line)
            continue
        if not _SAFE_PACKAGE_PATTERN.match(line):
            skipped.append(line)
            continue
        deps.append(line)
    return deps, skipped


def validate_build_config(
    config: BuildConfig,
    platform_name: str | None = None,
) -> list[str]:
    """Validate BuildConfig and return non-fatal warnings. Raises ValidationError on hard errors."""
    target_platform = platform_name or sys.platform
    warnings: list[str] = []

    if not config.script_path.strip():
        raise ValidationError("Please select a Python script to build.")

    script = Path(config.script_path).expanduser().resolve()
    if not script.is_file():
        raise ValidationError(f"Target script does not exist: {script}")
    if script.suffix.lower() not in {".py", ".pyw"}:
        raise ValidationError(f"Target script must be a .py or .pyw file: {script.name}")

    sanitize_app_name(config.app_name, fallback=script.stem)
    parse_version_tuple(config.metadata.version)
    parse_hidden_imports(config.hidden_imports)

    if config.output_dir.strip():
        out_dir = Path(config.output_dir).expanduser().resolve()
        if out_dir.exists() and not out_dir.is_dir():
            raise ValidationError(f"Output directory path is not a directory: {out_dir}")

    if config.work_dir.strip():
        work_dir = Path(config.work_dir).expanduser().resolve()
        if work_dir.exists() and not work_dir.is_dir():
            raise ValidationError(f"Work directory path is not a directory: {work_dir}")

    if config.icon_path.strip():
        icon_raw = config.icon_path.strip()
        if icon_raw != "NONE":
            icon = Path(icon_raw).expanduser()
            if not icon.is_absolute():
                icon = (script.parent / icon).resolve()
            if not icon.is_file():
                warnings.append(f"Icon file not found, ignoring: {icon}")
            else:
                ext = icon.suffix.lower()
                if ext not in _VALID_IMAGE_EXTS:
                    warnings.append(f"Unsupported icon extension {ext!r}, ignoring: {icon}")
                elif target_platform == "win32" and ext != ".ico":
                    warnings.append(
                        f"Icon {icon.name} is not .ico; Pillow is required for Windows conversion."
                    )
                elif target_platform == "darwin" and ext != ".icns":
                    warnings.append(
                        f"Icon {icon.name} is not .icns; Pillow is required for macOS conversion."
                    )

    if config.upx_dir.strip() and config.upx:
        upx = Path(config.upx_dir).expanduser().resolve()
        if not upx.is_dir():
            warnings.append(f"UPX directory does not exist, ignoring: {upx}")

    if config.admin_access and target_platform != "win32":
        warnings.append("UAC Admin elevation (--uac-admin) is only supported on Windows; skipped.")

    if config.strip and target_platform == "win32":
        warnings.append("Symbol stripping (--strip) is not recommended on Windows builds.")

    if config.disable_windowed_traceback:
        if not config.no_console:
            warnings.append(
                "--disable-windowed-traceback only applies to windowed builds; skipped."
            )
        elif target_platform not in ("win32", "darwin"):
            warnings.append(
                "--disable-windowed-traceback is only supported on Windows and macOS; skipped."
            )

    return warnings
