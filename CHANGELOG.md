# Changelog

All notable changes to PyExe-Builder are documented in this file.

## [2.1.0] - 2026-12-19

### Added
- **2D Outlined Vector Iconography**: Replaced 3D icons with crisp 2D outlined vector SVGs, HiDPI PNGs, and multi-size `.ico` generated via `scripts/render_icons.py` (`cairosvg` + `Pillow`), including stateful icons for disabled primary actions, danger hover states, and checked checkboxes.
- **Versioned JSON Build Profiles**: Added `pyexe_builder.core.profiles` (`save_profile`, `load_profile`, `serialize_build_config`, `deserialize_build_config`) with strict schema validation, atomic writes, size limits, and relative-path resolution.
- **Headless CLI**: Added `pyexe-builder-cli` console entry point and `pyexe_builder.core.cli` (`--version`, `--dry-run <profile.json>`, `--build <profile.json>`) with lazy Qt imports in `__main__.py`.
- **Expanded PyInstaller 6+ Controls**: Added `--collect-all`, `--exclude-module`, `--runtime-hook`, `--splash`, custom `--workpath`/`--specpath`, and Windows `ProductName` / `LegalTrademarks` metadata fields.
- **Workbench Ergonomics**: Added Save/Load/Reset profile toolbar actions, drag-and-drop support for `.py`/`.pyw`/`.json`/icon files, keyboard shortcuts (`Ctrl+B`, `Ctrl+S`, `Ctrl+O`, `Ctrl+Shift+C`, `Esc`), Export Log, and Open Output Folder.

### Security & Reliability
- Hardened path validation against null bytes, UNC network paths, circular symlink loops, `ENAMETOOLONG`, Unicode digit bypasses, drive-relative bundle destinations, and forged image headers.
- Sanitized subprocess environments (`PYTHONSAFEPATH=1`, stripped `PYTHONPATH`/`PYTHONSTARTUP`/`PYTHONHOME`/`LD_PRELOAD`/`DYLD_INSERT_LIBRARIES`) and upgraded `requirements.txt` installation to cancellable `Popen` with strict PEP 508 validation.
- Fixed WCAG 2.1 AA contrast for light-theme console `SUCCESS` text, dark-theme `QProgressBar`, scrollbars, and button focus rings.
- Restored native UTF-8 diacritics across `Español`, `Français`, and `Deutsch` catalogs and added `setBuddy` / `setAccessibleName` / tooltip shortcut hints across all controls.
- Enforced **100% statement and branch coverage** across the entire `pyexe_builder` package.

## [2.0.0] - 2026-12-19

### Added
- Ground-up Python 3.11+ & PyQt6 modernization with `src/pyexe_builder/` package architecture.
- Self-hosted JetBrainsMono Nerd Font and WCAG 2.1 AA Drafting Paper (Light) and Graphite Bench (Dark) themes.
- Strict `argv`-only PyInstaller 6+ command builder, process-group cancellable `SubprocessBuildRunner`, and injection-safe `VSVersionInfo` generator.
- 7-language i18n catalog (`en`, `es`, `fr`, `de`, `ja`, `ko`, `fil`).
- GitHub Actions CI matrix, cross-platform Release workflow, and GitHub Pages showcase with interactive Command Lab.
