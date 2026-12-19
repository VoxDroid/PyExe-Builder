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
        "CONIN$",
        "CONOUT$",
        *(f"COM{i}" for i in range(0, 10)),
        *(f"LPT{i}" for i in range(0, 10)),
    }
)
_APP_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SAFE_PACKAGE_PATTERN = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
    r"(?:\[[A-Za-z0-9._-]+(?:\s*,\s*[A-Za-z0-9._-]+)*\])?"
    r"(?:\s*(?:===|==|!=|<=|>=|~=|<(?!>)|>)\s*[A-Za-z0-9._*+-]+"
    r"(?:\s*,\s*(?:===|==|!=|<=|>=|~=|<(?!>)|>)\s*[A-Za-z0-9._*+-]+)*)?$"
)
_VERSION_PATTERN = re.compile(r"^[0-9]{1,5}(?:\.[0-9]{1,5}){0,3}$", re.ASCII)
_MODULE_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")
_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:[/\\]")
_DRIVE_ANY_RE = re.compile(r"^[A-Za-z]:")
_INVALID_DEST_CHARS = frozenset('<>:"|?*')
_CONTROL_CHARS = ("\x00", "\r", "\n", "\t")
_MAX_MODULE_LEN = 256
_MAX_PACKAGE_LEN = 256
_MAX_REQUIREMENTS_BYTES = 512 * 1024
_VALID_IMAGE_EXTS = frozenset({".ico", ".icns", ".png", ".jpg", ".jpeg", ".bmp", ".webp"})
_VALID_SPLASH_EXTS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"})


def _is_unc_path(raw: str) -> bool:
    return raw.startswith("\\\\") or raw.startswith("//")


def _ensure_safe_path_str(raw: str, label: str) -> str:
    if "\x00" in raw or "\r" in raw or "\n" in raw:
        raise ValidationError(f"{label} contains invalid control characters.")
    cleaned = raw.strip()
    if _is_unc_path(cleaned):
        raise ValidationError(f"{label} cannot use a network UNC path: {cleaned!r}")
    return cleaned


def _safe_resolve(raw: str, *, base_dir: Path | None, label: str) -> Path:
    cleaned = _ensure_safe_path_str(raw, label)
    try:
        candidate = Path(cleaned).expanduser()
        if base_dir is not None and not candidate.is_absolute():
            return (base_dir / candidate).resolve()
        return candidate.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValidationError(f"Invalid {label.lower()}: {exc}") from exc


def _has_valid_image_magic(path: Path, ext: str) -> bool:
    try:
        with path.open("rb") as handle:
            header = handle.read(16)
    except OSError:
        return False
    if ext == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".ico":
        return header.startswith(b"\x00\x00\x01\x00")
    if ext == ".icns":
        return header.startswith(b"icns")
    if ext in (".jpg", ".jpeg"):
        return header.startswith(b"\xff\xd8\xff")
    if ext == ".bmp":
        return header.startswith(b"BM")
    if ext == ".gif":
        return header.startswith((b"GIF87a", b"GIF89a"))
    if ext == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def is_safe_package_spec(spec: str) -> bool:
    """Return True if spec is a safe PEP 508 PyPI requirement without flags or URLs."""
    if not spec or len(spec) > _MAX_PACKAGE_LEN:
        return False
    if any(ch in spec for ch in _CONTROL_CHARS):
        return False
    if spec.startswith("-") or "://" in spec or "@" in spec or "/" in spec or "\\" in spec:
        return False
    return bool(_SAFE_PACKAGE_PATTERN.match(spec))


def sanitize_app_name(raw_name: str, fallback: str = "app") -> str:
    """Validate and return a safe executable name across Windows, macOS, and Linux."""
    if any(ch in raw_name for ch in _CONTROL_CHARS) or any(ch in fallback for ch in _CONTROL_CHARS):
        raise ValidationError("Application name contains invalid control characters.")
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


def parse_module_names(entries: tuple[str, ...], *, label: str = "hidden import") -> list[str]:
    """Validate dotted Python module names for PyInstaller module flags."""
    validated: list[str] = []
    seen: set[str] = set()
    for raw in entries:
        if any(ch in raw for ch in _CONTROL_CHARS):
            raise ValidationError(f"Invalid {label} module name: {raw!r}")
        item = raw.strip()
        if not item:
            continue
        if len(item) > _MAX_MODULE_LEN or not _MODULE_NAME_PATTERN.match(item):
            raise ValidationError(f"Invalid {label} module name: {item!r}")
        if item not in seen:
            seen.add(item)
            validated.append(item)
    return validated


def parse_hidden_imports(entries: tuple[str, ...]) -> list[str]:
    """Validate dotted Python module names for --hidden-import."""
    return parse_module_names(entries, label="hidden import")


def parse_runtime_hooks(
    entries: tuple[str, ...],
    base_dir: Path,
) -> tuple[list[str], list[str]]:
    """Resolve and validate --runtime-hook Python script paths."""
    resolved: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for raw in entries:
        if not raw.strip():
            continue
        try:
            hook_path = _safe_resolve(raw, base_dir=base_dir, label="Runtime hook")
        except ValidationError as exc:
            warnings.append(f"Invalid runtime hook path, skipped: {exc}")
            continue
        if not hook_path.is_file():
            warnings.append(f"Runtime hook not found, skipped: {hook_path}")
            continue
        if hook_path.suffix.lower() != ".py":
            warnings.append(f"Runtime hook must be a .py file, skipped: {hook_path.name}")
            continue
        hook_str = str(hook_path)
        if hook_str not in seen:
            seen.add(hook_str)
            resolved.append(hook_str)
    return resolved, warnings


def _split_source_dest(item: str, separator: str, base_dir: Path) -> tuple[str, str, bool]:
    """Split a PyInstaller SOURCE<sep>DEST entry without breaking Windows drive letters."""
    start_idx = 2 if _DRIVE_PREFIX_RE.match(item) else 0
    rest = item[start_idx:]
    sep_positions = [i for i, ch in enumerate(rest) if ch in (":", ";")]
    if not sep_positions:
        return item, ".", False
    target_positions = [i for i in sep_positions if rest[i] == separator]
    if len(sep_positions) > 1:
        return item, ".", True
    if not target_positions:
        try:
            literal_path = Path(item)
            if not literal_path.is_absolute():
                literal_path = base_dir / literal_path
            if literal_path.exists():
                return item, ".", False
        except OSError:
            pass
    split_pos = target_positions[0] if target_positions else sep_positions[0]
    src_raw = item[: start_idx + split_pos].strip()
    dest_raw = rest[split_pos + 1 :].strip() or "."
    return src_raw, dest_raw, False


def _is_safe_bundle_dest(dest: str) -> bool:
    """Ensure PyInstaller bundle destination is relative and free of traversal or reserved names."""
    if not dest or any(ch in dest for ch in _CONTROL_CHARS):
        return False
    if dest == ".":
        return True
    if dest.startswith(("/", "\\")) or _DRIVE_ANY_RE.match(dest):
        return False
    if any(ch in _INVALID_DEST_CHARS for ch in dest):
        return False
    normalized = dest.replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]
    for part in parts:
        if part == ".." or part.endswith((".", " ")):
            return False
        if part.split(".")[0].upper() in _WINDOWS_RESERVED_NAMES:
            return False
    return True


def parse_data_entries(
    entries: tuple[str, ...],
    base_dir: Path,
    separator: str | None = None,
) -> tuple[list[str], list[str]]:
    """Resolve and validate --add-data / --add-binary entries."""
    sep = separator if separator is not None else os.pathsep
    formatted: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()

    for raw in entries:
        if "\x00" in raw or "\r" in raw or "\n" in raw:
            warnings.append("Invalid control character in bundle entry, skipped.")
            continue
        item = raw.strip()
        if not item:
            continue
        src_raw, dest, ambiguous = _split_source_dest(item, sep, base_dir)
        if ambiguous:
            warnings.append(f"Ambiguous separator in bundle entry, skipped: {item}")
            continue
        if not src_raw:
            warnings.append(f"Missing source path in bundle entry, skipped: {item}")
            continue
        if not _is_safe_bundle_dest(dest):
            warnings.append(f"Unsafe bundle destination path, skipped: {item}")
            continue

        try:
            src_path = _safe_resolve(src_raw, base_dir=base_dir, label="Bundle source")
        except ValidationError as exc:
            warnings.append(f"Invalid bundle source path, skipped: {exc}")
            continue

        if not src_path.exists():
            warnings.append(f"Path not found, skipped: {src_path}")
            continue

        src_str = str(src_path)
        check_part = src_str[2:] if _DRIVE_PREFIX_RE.match(src_str) else src_str
        if sep in check_part or ":" in check_part:
            warnings.append(
                f"Source path contains unsupported separator character, skipped: {src_path}"
            )
            continue

        entry_str = f"{src_str}{sep}{dest}"
        if entry_str not in seen:
            seen.add(entry_str)
            formatted.append(entry_str)

    return formatted, warnings


def parse_requirements_file(req_path: Path) -> tuple[list[str], list[str]]:
    """Parse safe PyPI requirement specifiers from a requirements.txt file."""
    if not req_path.is_file():
        return [], []

    deps: list[str] = []
    skipped: list[str] = []
    try:
        if req_path.stat().st_size > _MAX_REQUIREMENTS_BYTES:
            return [], [f"Requirements file exceeds size limit: {req_path}"]
        raw_text = req_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], [f"Unreadable requirements file: {req_path}"]

    for raw_line in raw_text.splitlines():
        line = re.split(r"(?:^|\s)#", raw_line, maxsplit=1)[0].strip()
        if not line:
            continue
        if not is_safe_package_spec(line):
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

    script = _safe_resolve(config.script_path, base_dir=None, label="Target script path")
    if not script.is_file():
        raise ValidationError(f"Target script does not exist: {script}")
    if script.suffix.lower() not in {".py", ".pyw"}:
        raise ValidationError(f"Target script must be a .py or .pyw file: {script.name}")

    sanitize_app_name(config.app_name, fallback=script.stem)
    parse_version_tuple(config.metadata.version)
    parse_hidden_imports(config.hidden_imports)
    parse_module_names(config.collect_all, label="collect-all")
    parse_module_names(config.exclude_modules, label="exclude-module")

    if config.output_dir.strip():
        out_dir = _safe_resolve(config.output_dir, base_dir=None, label="Output directory")
        if out_dir.exists() and not out_dir.is_dir():
            raise ValidationError(f"Output directory path is not a directory: {out_dir}")

    if config.work_dir.strip():
        work_dir = _safe_resolve(config.work_dir, base_dir=None, label="Work directory")
        if work_dir.exists() and not work_dir.is_dir():
            raise ValidationError(f"Work directory path is not a directory: {work_dir}")

    if config.icon_path.strip():
        icon_raw = _ensure_safe_path_str(config.icon_path, "Icon path")
        if icon_raw.upper() != "NONE":
            icon = _safe_resolve(icon_raw, base_dir=script.parent, label="Icon path")
            if not icon.is_file():
                warnings.append(f"Icon file not found, ignoring: {icon}")
            else:
                ext = icon.suffix.lower()
                if ext not in _VALID_IMAGE_EXTS:
                    warnings.append(f"Unsupported icon extension {ext!r}, ignoring: {icon}")
                elif not _has_valid_image_magic(icon, ext):
                    warnings.append(f"Icon file header does not match {ext!r}, ignoring: {icon}")
                elif target_platform == "win32" and ext != ".ico":
                    warnings.append(
                        f"Icon {icon.name} is not .ico; Pillow is required for Windows conversion."
                    )
                elif target_platform == "darwin" and ext != ".icns":
                    warnings.append(
                        f"Icon {icon.name} is not .icns; Pillow is required for macOS conversion."
                    )

    if config.splash_image.strip():
        splash = _safe_resolve(config.splash_image, base_dir=script.parent, label="Splash image")
        if target_platform == "darwin":
            warnings.append("Splash screen (--splash) is not supported on macOS; skipped.")
        elif not splash.is_file():
            warnings.append(f"Splash image not found, ignoring: {splash}")
        elif splash.suffix.lower() not in _VALID_SPLASH_EXTS:
            warnings.append(
                f"Unsupported splash image extension {splash.suffix.lower()!r}, ignoring: {splash}"
            )
        elif not _has_valid_image_magic(splash, splash.suffix.lower()):
            warnings.append(
                f"Splash image header does not match {splash.suffix.lower()!r}, ignoring: {splash}"
            )

    if config.upx_dir.strip() and config.upx:
        upx = _safe_resolve(config.upx_dir, base_dir=None, label="UPX directory")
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
