"""Bootstrap launcher for PyExe-Builder v2.1.0.

Uses the current Python environment when PyQt6 and PyInstaller are installed,
or creates an isolated `.builder_env` installing from `pyproject.toml`.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import venv
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
ENV_DIR = ROOT_DIR / ".builder_env"


def _env_python(env_dir: Path) -> Path:
    if sys.platform == "win32":
        return env_dir / "Scripts" / "python.exe"
    return env_dir / "bin" / "python"


def _has_runtime_deps() -> bool:
    return (
        importlib.util.find_spec("PyQt6") is not None
        and importlib.util.find_spec("psutil") is not None
        and importlib.util.find_spec("PyInstaller") is not None
    )


def _env_has_deps(py_exe: Path) -> bool:
    check = subprocess.run(
        [str(py_exe), "-c", "import PyQt6, psutil, PyInstaller"],
        capture_output=True,
        check=False,
    )
    return check.returncode == 0


def ensure_environment() -> Path:
    """Return a Python executable with PyExe-Builder dependencies available."""
    if _has_runtime_deps():
        return Path(sys.executable)
    py_exe = _env_python(ENV_DIR)
    if not py_exe.exists():
        print(f"Creating virtual environment at {ENV_DIR}...")
        venv.EnvBuilder(with_pip=True).create(str(ENV_DIR))
    if not _env_has_deps(py_exe):
        subprocess.check_call([str(py_exe), "-m", "pip", "install", "-e", str(ROOT_DIR)])
    return py_exe


def main() -> int:
    py_exe = ensure_environment()
    if py_exe.resolve() == Path(sys.executable).resolve():
        src_dir = ROOT_DIR / "src"
        if str(src_dir) not in sys.path:
            sys.path.insert(0, str(src_dir))
        from pyexe_builder.__main__ import main as run_app

        return run_app()
    completed = subprocess.run([str(py_exe), "-m", "pyexe_builder", *sys.argv[1:]], check=False)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
