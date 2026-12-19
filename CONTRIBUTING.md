# Contributing to PyExe-Builder

Thank you for your interest in contributing to PyExe-Builder.

## Getting Started

1. Fork the repository at https://github.com/VoxDroid/PyExe-Builder.
2. Clone your fork and create a feature branch:
   ```bash
   git clone https://github.com/VoxDroid/PyExe-Builder.git
   cd PyExe-Builder
   git checkout -b feat/your-feature
   ```
3. Install in editable mode with development tools (Python 3.11+):
   ```bash
   pip install -e ".[dev]"
   ```

## Project Layout

- `src/pyexe_builder/core/` — validation, PyInstaller command assembly, Windows VSVersionInfo, subprocess runner
- `src/pyexe_builder/ui/` — theme tokens (`theme.py`), reusable widgets (`widgets.py`), main window (`main_window.py`)
- `src/pyexe_builder/i18n/` — localization catalog (`en`, `es`, `fr`, `de`, `ja`, `ko`, `fil`)
- `tests/` — pytest suite with branch coverage enforcement
- `docs/` — static GitHub Pages site

## Quality Gates

Before opening a pull request, ensure all checks pass locally:

```bash
ruff check src tests scripts app.py start.py
mypy src tests
QT_QPA_PLATFORM=offscreen pytest --cov --cov-report=term-missing
```

Please follow the [Pull Request Template](.github/PULL_REQUEST_TEMPLATE.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
