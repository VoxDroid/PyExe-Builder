# PyExe-Builder

Precision PyQt6 desktop workbench for packaging Python applications into standalone executables with PyInstaller 6+.

- **Documentation & Command Lab**: [voxdroid.github.io/PyExe-Builder](https://voxdroid.github.io/PyExe-Builder/)
- **Releases**: [GitHub Releases](https://github.com/VoxDroid/PyExe-Builder/releases)
- **License**: MIT

![PyExe-Builder v2.0.0 in Drafting Paper light theme](docs/assets/ui_light.png)

## What Changed in v2.0.0

PyExe-Builder v2.0.0 replaces the legacy monolithic `app.py` with a modular, fully typed `src/pyexe_builder/` package designed for PyInstaller 6+ across Windows, Linux, and macOS:

- **Non-blocking subprocess builds**: Executes `python -m PyInstaller` in a background worker thread via `subprocess.Popen` with live HTML-escaped log streaming and real build cancellation.
- **PyInstaller 6+ flag compliance**: Removes the obsolete `--key` flag, provides explicit `--debug=<mode>` selection (`all`, `imports`, `bootloader`, `noarchive`), passes `--noupx` unless opted in, and gates Windows-only flags (`--version-file`, `--uac-admin`) by platform.
- **Injection-safe Windows metadata**: Serializes `VSVersionInfo` strings with `repr()` escaping and strict 4-part integer version validation; rejects path traversal and reserved Windows names in executable names.
- **Opt-in dependency installation**: Dependency scanning from `requirements.txt` defaults to off, skips pip option flags, and requires explicit confirmation before invoking `python -m pip install`.
- **Calibrated dual-theme UI**: Hairline-bordered **Drafting Paper** (light) and **Graphite Bench** (dark) themes using self-hosted **JetBrainsMono Nerd Font** and headless **Blender Cycles**-rendered project and toolbar icons.
- **100% core branch coverage**: Verified in GitHub Actions across Linux, Windows, and macOS with `ruff`, `mypy --strict`, and `pytest --cov`.

![PyExe-Builder v2.0.0 in Graphite Bench dark theme](docs/assets/ui_dark.png)

## Installation

Requires **Python 3.11+**.

```bash
git clone https://github.com/VoxDroid/PyExe-Builder.git
cd PyExe-Builder
pip install .
pyexe-builder
```

Alternatively, launch directly from a cloned checkout:

```bash
python -m pyexe_builder
# or via backward-compatible shims:
python app.py
python start.py
```

## Project Layout

```text
PyExe-Builder/
├── .github/workflows/       # Cross-platform CI, release builds, and GitHub Pages deploy
├── docs/                    # CSP-hardened GitHub Pages site + Command Lab
├── scripts/
│   └── render_icons.py      # Headless Blender Cycles iconography pipeline
├── src/pyexe_builder/
│   ├── assets/
│   │   ├── fonts/           # Self-hosted JetBrainsMono Nerd Font (4 weights)
│   │   └── icons/           # Blender-rendered app_icon.{png,ico} + light/dark UI icons
│   ├── core/                # Models, validation, VSVersionInfo, command builder, runner
│   ├── i18n/                # EN, JA, KO, FIL translations (strict key parity)
│   └── ui/                  # Theme tokens, widgets, and MainWindow
├── tests/                   # Unit & headless Qt tests (100% core branch coverage)
├── app.py                   # Backward-compatible entry shim
├── start.py                 # Environment bootstrap shim
└── pyproject.toml           # PEP 621 packaging, Ruff, Mypy, Pytest config
```

## Development & Verification

```bash
pip install -e ".[dev]"
ruff check src tests scripts app.py start.py
mypy src
QT_QPA_PLATFORM=offscreen pytest --cov --cov-report=term-missing
```

To regenerate the Blender iconography assets headless (requires Blender 3.4+):

```bash
blender --background --python scripts/render_icons.py
```

## Notes on Platform Separators

When adding `--add-data` or `--add-binary` entries in the Dependencies tab:
- **Windows**: `source_path;dest_dir`
- **Linux / macOS**: `source_path:dest_dir`

If no destination is given, PyExe-Builder defaults to `.` (bundle root).
