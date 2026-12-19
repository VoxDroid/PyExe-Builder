"""CLI / GUI entry point for `python -m pyexe_builder` and `pyexe-builder`."""

from __future__ import annotations

import sys

from pyexe_builder import APP_NAME, APP_ORG
from pyexe_builder.core.cli import run_cli


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv if argv is None else argv
    cli_args = raw_argv[1:] if len(raw_argv) > 1 else []
    cli_code = run_cli(cli_args)
    if cli_code is not None:
        return cli_code

    from PyQt6.QtWidgets import QApplication

    from pyexe_builder.ui.main_window import MainWindow

    app = QApplication(raw_argv)
    app.setStyle("Fusion")
    app.setOrganizationName(APP_ORG)
    app.setApplicationName(APP_NAME)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
