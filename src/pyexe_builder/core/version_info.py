from __future__ import annotations

import os
import tempfile
import unicodedata
from pathlib import Path

from pyexe_builder.core.models import VersionMetadata
from pyexe_builder.core.validation import parse_version_tuple, sanitize_app_name


def _safe_str(value: str) -> str:
    """Safely encode a metadata string as a Python literal, stripping control/bidi characters."""
    normalized = value.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    cleaned = "".join(
        ch for ch in normalized if unicodedata.category(ch) not in ("Cc", "Cf")
    )
    return repr(cleaned)


def generate_version_info(metadata: VersionMetadata, app_name: str) -> str:
    """Generate a valid, injection-safe PyInstaller Windows VSVersionInfo spec."""
    safe_name = sanitize_app_name(app_name)
    ver_tuple = parse_version_tuple(metadata.version)
    ver_str = ".".join(str(v) for v in ver_tuple)

    company = _safe_str(metadata.company_name or "Independent")
    description = _safe_str(metadata.product_description or safe_name)
    copyright_text = _safe_str(metadata.copyright_text)
    trademark = _safe_str(metadata.trademark)
    product_name = _safe_str(metadata.product_name or safe_name)
    internal_name = _safe_str(safe_name)
    orig_filename = _safe_str(f"{safe_name}.exe")
    ver_literal = _safe_str(ver_str)

    return "\n".join(
        [
            "# UTF-8",
            "VSVersionInfo(",
            "  ffi=FixedFileInfo(",
            f"    filevers={ver_tuple!r},",
            f"    prodvers={ver_tuple!r},",
            "    mask=0x3f,",
            "    flags=0x0,",
            "    OS=0x40004,",
            "    fileType=0x1,",
            "    subtype=0x0,",
            "    date=(0, 0),",
            "  ),",
            "  kids=[",
            "    StringFileInfo([",
            "      StringTable(",
            "        '040904B0',",
            "        [",
            f"          StringStruct('CompanyName', {company}),",
            f"          StringStruct('FileDescription', {description}),",
            f"          StringStruct('FileVersion', {ver_literal}),",
            f"          StringStruct('InternalName', {internal_name}),",
            f"          StringStruct('LegalCopyright', {copyright_text}),",
            f"          StringStruct('LegalTrademarks', {trademark}),",
            f"          StringStruct('OriginalFilename', {orig_filename}),",
            f"          StringStruct('ProductName', {product_name}),",
            f"          StringStruct('ProductVersion', {ver_literal}),",
            "        ],",
            "      )",
            "    ]),",
            "    VarFileInfo([VarStruct('Translation', [1033, 1200])]),",
            "  ],",
            ")",
            "",
        ]
    )


def write_version_info_file(
    metadata: VersionMetadata,
    app_name: str,
    target_dir: Path,
) -> Path:
    """Write VSVersionInfo content to a unique, symlink-safe temporary file and return its path."""
    target_dir.mkdir(parents=True, exist_ok=True)
    content = generate_version_info(metadata, app_name)
    fd, tmp_name = tempfile.mkstemp(
        prefix="pyexe_version_",
        suffix=".txt",
        dir=str(target_dir),
    )
    tmp_path = Path(tmp_name)
    try:
        handle = os.fdopen(fd, "w", encoding="utf-8")
    except Exception:
        os.close(fd)
        tmp_path.unlink(missing_ok=True)
        raise
    try:
        with handle:
            handle.write(content)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return tmp_path
