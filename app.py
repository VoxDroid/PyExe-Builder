"""Backward-compatible launcher shim for PyExe-Builder v2.1.0."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from pyexe_builder.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
