"""Headless CLI runner for PyExe-Builder profiles (--version, --dry-run, --build)."""

from __future__ import annotations

import argparse
import io
import sys
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import TextIO

from pyexe_builder import APP_NAME, __version__
from pyexe_builder.core.command import build_pyinstaller_command, format_command_preview
from pyexe_builder.core.models import BuildStatus
from pyexe_builder.core.profiles import load_profile
from pyexe_builder.core.runner import SubprocessBuildRunner
from pyexe_builder.core.validation import ValidationError, sanitize_app_name
from pyexe_builder.core.version_info import write_version_info_file


def build_arg_parser(*, prog: str = "pyexe-builder") -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog,
        description="Precision PyQt6 desktop workbench and headless CLI for PyInstaller 6+.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--version",
        action="store_true",
        help="Print PyExe-Builder version and exit.",
    )
    group.add_argument(
        "--dry-run",
        metavar="PROFILE",
        help="Validate a JSON build profile and print the PyInstaller command without running.",
    )
    group.add_argument(
        "--build",
        metavar="PROFILE",
        help="Validate and execute a JSON build profile headlessly without launching the GUI.",
    )
    return parser


def _safe_stream(stream: TextIO | None, fallback: TextIO | None) -> TextIO:
    if stream is not None:
        return stream
    if fallback is not None:
        return fallback
    return io.StringIO()


def run_cli(
    argv: Sequence[str],
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    runner: SubprocessBuildRunner | None = None,
    platform_name: str | None = None,
    prog: str = "pyexe-builder",
) -> int | None:
    """Execute CLI subcommands if flags are provided; return None to launch the GUI."""
    out = _safe_stream(stdout, sys.stdout)
    err = _safe_stream(stderr, sys.stderr)
    if not argv:
        return None

    parser = build_arg_parser(prog=prog)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            args = parser.parse_args(list(argv))
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 1

    if args.version:
        out.write(f"{APP_NAME} {__version__}\n")
        return 0

    is_dry_run = args.dry_run is not None
    profile_arg = args.dry_run if is_dry_run else args.build
    if profile_arg is None:
        return None

    target_platform = platform_name or sys.platform
    version_file: Path | None = None
    try:
        if not profile_arg.strip():
            raise ValidationError("Profile path cannot be empty.")
        config = load_profile(Path(profile_arg))
        cmd, warnings = build_pyinstaller_command(config, platform_name=target_platform)
        for warn in warnings:
            err.write(f"WARNING: {warn}\n")

        if is_dry_run:
            out.write(f"{format_command_preview(cmd)}\n")
            return 0

        if config.auto_deps:
            err.write(
                "WARNING: auto_deps is ignored in headless CLI mode; "
                "install requirements.txt explicitly before running --build.\n"
            )

        script_path = Path(config.script_path).expanduser().resolve()
        safe_name = sanitize_app_name(config.app_name, fallback=script_path.stem)
        if target_platform == "win32":
            work_root = (
                Path(config.work_dir).expanduser().resolve()
                if config.work_dir.strip()
                else (script_path.parent / "build" / safe_name).resolve()
            )
            version_file = write_version_info_file(config.metadata, safe_name, work_root)
            cmd, _ = build_pyinstaller_command(
                config,
                platform_name=target_platform,
                version_file=version_file,
            )

        out_dir = (
            Path(config.output_dir).expanduser().resolve()
            if config.output_dir.strip()
            else script_path.parent / "dist"
        )
        active_runner = runner if runner is not None else SubprocessBuildRunner()

        def _log(msg: str, lvl: str) -> None:
            target = err if lvl in ("WARNING", "ERROR") else out
            target.write(f"[{lvl}] {msg}\n")

        result = active_runner.run(
            cmd,
            cwd=script_path.parent,
            on_log=_log,
            output_dir=out_dir,
        )
        if result.status == BuildStatus.SUCCESS:
            out.write(f"Build succeeded -> {result.output_dir}\n")
            return 0
        err.write(f"ERROR: {result.error_message or 'Build failed.'}\n")
        return result.return_code if result.return_code > 0 else 1
    except KeyboardInterrupt:
        err.write("ERROR: Build interrupted by user.\n")
        return 130
    except ValidationError as exc:
        err.write(f"ERROR: {exc}\n")
        return 2
    except OSError as exc:
        err.write(f"ERROR: {exc}\n")
        return 1
    finally:
        if version_file is not None:
            version_file.unlink(missing_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point for `pyexe-builder-cli`."""
    raw = list(sys.argv[1:] if argv is None else argv)
    code = run_cli(raw if raw else ["--help"], prog="pyexe-builder-cli")
    return 0 if code is None else code
