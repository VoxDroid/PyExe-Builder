# Changelog

All notable changes to PyExe-Builder are documented in this file.

## [2.0.0] - 2026-12-19

### Added
- Modular `src/pyexe_builder/` architecture separating `core/`, `i18n/`, and `ui/`.
- PEP 621 `pyproject.toml` packaging with `pyexe-builder` GUI script entry point.
- Non-blocking `QThread` + `subprocess.Popen` build runner with live log streaming and **Cancel Build**.
- Live PyInstaller 6+ command preview pane with one-click copy.
- Calibrated **Drafting Paper** (light) and **Graphite Bench** (dark) themes with self-hosted **JetBrainsMono Nerd Font**.
- Headless Blender Cycles iconography pipeline (`scripts/render_icons.py`) producing `app_icon.png`, multi-size `app_icon.ico`, and light/dark UI icon sets.
- 100% branch coverage `pytest` suite across `core`, `i18n`, and `ui.theme`, plus `ruff` and `mypy --strict`.
- Cross-platform GitHub Actions CI, PyInstaller release bundling workflow, and CSP-hardened GitHub Pages site (`docs/`).

### Changed
- `auto_deps` now defaults to off and requires explicit user confirmation after parsing `requirements.txt`.
- Replaced bare `--debug` checkbox with explicit PyInstaller 6+ `--debug=<mode>` selector.
- Gated `--version-file` and `--uac-admin` flags to Windows (`win32`) only.
- Completed 4-language localization (`en`, `ja`, `ko`, `fil`) with strict key parity.

### Security
- Fixed `VSVersionInfo` template code injection via strict `repr()` string serialization and integer version validation.
- Added `app_name` path-traversal and Windows reserved-name sanitization.
- Added `html.escape()` to console log rendering to prevent HTML/rich-text injection.
- Filtered pip CLI flags (`-r`, `--index-url`, etc.) when parsing `requirements.txt`.

### Removed
- Removed defunct PyInstaller `--key` flag (removed in PyInstaller 6.0) and plaintext key logging.
- Removed `qtawesome` runtime dependency, legacy `Poppins-Regular.ttf`, and duplicate `icon.ico`.
