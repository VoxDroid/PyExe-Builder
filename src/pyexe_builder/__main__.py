"""CLI / GUI entry point for `python -m pyexe_builder` and `pyexe-builder`."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from pyexe_builder import APP_NAME, APP_ORG
from pyexe_builder.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    app = QApplication(sys.argv if argv is None else argv)
    app.setStyle("Fusion")
    app.setOrganizationName(APP_ORG)
    app.setApplicationName(APP_NAME)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
