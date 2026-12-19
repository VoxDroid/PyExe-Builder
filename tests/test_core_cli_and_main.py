from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import Any

import pytest

from pyexe_builder import __version__
from pyexe_builder.__main__ import main as pkg_main
from pyexe_builder.core.cli import _safe_stream, run_cli
from pyexe_builder.core.cli import main as cli_main
from pyexe_builder.core.models import BuildConfig, BuildResult, BuildStatus, VersionMetadata
from pyexe_builder.core.profiles import save_profile
from pyexe_builder.core.runner import SubprocessBuildRunner


class _StubRunner(SubprocessBuildRunner):
    def __init__(self, result: BuildResult, *, raise_exc: BaseException | None = None) -> None:
        super().__init__()
        self._result = result
        self._raise_exc = raise_exc
        self.seen_cmds: list[list[str]] = []

    def run(
        self, command: Any, *, cwd: Any = None, on_log: Any = None, output_dir: Any = None
    ) -> BuildResult:
        self.seen_cmds.append(list(command))
        if self._raise_exc is not None:
            raise self._raise_exc
        if on_log is not None:
            on_log("info line", "INFO")
            on_log("warn line", "WARNING")
            on_log("err line", "ERROR")
        return self._result


def test_safe_stream_fallbacks() -> None:
    buf = io.StringIO()
    assert _safe_stream(buf, None) is buf
    assert _safe_stream(None, buf) is buf
    fallback = _safe_stream(None, None)
    assert isinstance(fallback, io.StringIO)


def test_cli_no_args_version_help_and_parse_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    out, err = io.StringIO(), io.StringIO()
    assert run_cli([], stdout=out, stderr=err) is None

    assert run_cli(["--version"], stdout=out, stderr=err) == 0
    assert __version__ in out.getvalue()

    out2, err2 = io.StringIO(), io.StringIO()
    assert run_cli(["--help"], stdout=out2, stderr=err2) == 0
    assert "pyexe-builder" in out2.getvalue()

    out3, err3 = io.StringIO(), io.StringIO()
    assert run_cli(["--unknown-flag"], stdout=out3, stderr=err3) == 2

    # Non-int SystemExit.code maps to exit code 1
    import argparse

    monkeypatch.setattr(
        argparse.ArgumentParser,
        "parse_args",
        lambda *_a, **_kw: (_ for _ in ()).throw(SystemExit("fatal")),
    )
    assert run_cli(["--version"], stdout=io.StringIO(), stderr=io.StringIO()) == 1


def test_cli_parser_returns_none_when_no_action(monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    monkeypatch.setattr(
        argparse.ArgumentParser,
        "parse_args",
        lambda *_a, **_kw: argparse.Namespace(version=False, dry_run=None, build=None),
    )
    assert run_cli(["--noop"], stdout=io.StringIO(), stderr=io.StringIO()) is None


def test_cli_dry_run_and_build_flows(tmp_path: Path) -> None:
    script = tmp_path / "entry.py"
    script.write_text("print('hi')\n", encoding="utf-8")

    # Empty profile path -> exit 2
    out, err = io.StringIO(), io.StringIO()
    assert run_cli(["--dry-run", "   "], stdout=out, stderr=err) == 2
    assert "Profile path cannot be empty" in err.getvalue()

    # Dry run with warnings (e.g. admin_access on linux)
    profile = tmp_path / "p.json"
    save_profile(
        BuildConfig(
            script_path=str(script),
            app_name="demo",
            admin_access=True,
            auto_deps=True,
            metadata=VersionMetadata(version="2.1.0.0", company_name="VoxDroid"),
        ),
        profile,
    )
    out, err = io.StringIO(), io.StringIO()
    assert run_cli(["--dry-run", str(profile)], stdout=out, stderr=err, platform_name="linux") == 0
    assert "PyInstaller" in out.getvalue()
    assert "WARNING:" in err.getvalue()

    # Headless --build success on win32 (creates/cleans version file) + defaults
    runner_ok = _StubRunner(
        BuildResult(
            status=BuildStatus.SUCCESS,
            return_code=0,
            command=(),
            duration_seconds=0.1,
            output_dir=tmp_path / "dist",
        )
    )
    out, err = io.StringIO(), io.StringIO()
    code = run_cli(
        ["--build", str(profile)],
        stdout=out,
        stderr=err,
        runner=runner_ok,
        platform_name="win32",
    )
    assert code == 0
    assert "[INFO] info line" in out.getvalue()
    assert "[WARNING] warn line" in err.getvalue()
    assert "[ERROR] err line" in err.getvalue()
    assert "auto_deps is ignored" in err.getvalue()
    assert "Build succeeded" in out.getvalue()
    assert any(a.startswith("--version-file=") for a in runner_ok.seen_cmds[0])
    # Version file was cleaned up
    ver_arg = next(a for a in runner_ok.seen_cmds[0] if a.startswith("--version-file="))
    assert not Path(ver_arg.split("=", 1)[1]).exists()

    # Headless --build with explicit dirs, auto_deps=False, failure return codes
    profile2 = tmp_path / "p2.json"
    save_profile(
        BuildConfig(
            script_path=str(script),
            app_name="demo2",
            output_dir=str(tmp_path / "custom_dist"),
            work_dir=str(tmp_path / "custom_work"),
            auto_deps=False,
        ),
        profile2,
    )
    runner_fail = _StubRunner(
        BuildResult(
            status=BuildStatus.FAILED,
            return_code=3,
            command=(),
            duration_seconds=0.1,
            error_message="boom",
        )
    )
    out, err = io.StringIO(), io.StringIO()
    assert (
        run_cli(
            ["--build", str(profile2)],
            stdout=out,
            stderr=err,
            runner=runner_fail,
            platform_name="win32",
        )
        == 3
    )
    assert "ERROR: boom" in err.getvalue()

    runner_fail_zero = _StubRunner(
        BuildResult(
            status=BuildStatus.FAILED,
            return_code=0,
            command=(),
            duration_seconds=0.1,
            error_message="",
        )
    )
    out, err = io.StringIO(), io.StringIO()
    assert (
        run_cli(
            ["--build", str(profile2)],
            stdout=out,
            stderr=err,
            runner=runner_fail_zero,
            platform_name="linux",
        )
        == 1
    )

    # KeyboardInterrupt -> exit 130
    runner_kbd = _StubRunner(
        BuildResult(status=BuildStatus.CANCELLED, return_code=-1, command=(), duration_seconds=0.0),
        raise_exc=KeyboardInterrupt(),
    )
    out, err = io.StringIO(), io.StringIO()
    assert (
        run_cli(
            ["--build", str(profile2)],
            stdout=out,
            stderr=err,
            runner=runner_kbd,
            platform_name="linux",
        )
        == 130
    )
    assert "interrupted" in err.getvalue()


def test_cli_default_runner_and_entrypoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = tmp_path / "entry.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    profile = tmp_path / "p.json"
    save_profile(BuildConfig(script_path=str(script)), profile)

    monkeypatch.setattr(
        SubprocessBuildRunner,
        "run",
        lambda self, cmd, **_kw: BuildResult(
            status=BuildStatus.SUCCESS,
            return_code=0,
            command=tuple(cmd),
            duration_seconds=0.1,
            output_dir=tmp_path,
        ),
    )
    assert (
        run_cli(
            ["--build", str(profile)],
            stdout=io.StringIO(),
            stderr=io.StringIO(),
            platform_name="linux",
        )
        == 0
    )

    # cli.main with empty argv prints help and returns 0; with --version returns 0
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    assert cli_main([]) == 0
    assert cli_main(["--version"]) == 0
    monkeypatch.setattr(sys, "argv", ["pyexe-builder-cli", "--version"])
    assert cli_main() == 0

    # __main__.main CLI dispatch branch
    assert pkg_main(["pyexe-builder", "--version"]) == 0
    monkeypatch.setattr(sys, "argv", ["pyexe-builder", "--version"])
    assert pkg_main() == 0

    # __main__.main GUI launch branch (mocked QApplication and MainWindow)
    events: list[str] = []

    class _FakeApp:
        def __init__(self, _argv: list[str]) -> None:
            events.append("app_init")

        def setStyle(self, style: str) -> None:  # noqa: N802
            events.append(f"style:{style}")

        def setOrganizationName(self, org: str) -> None:  # noqa: N802
            events.append(f"org:{org}")

        def setApplicationName(self, name: str) -> None:  # noqa: N802
            events.append(f"name:{name}")

        def exec(self) -> int:
            events.append("exec")
            return 0

    class _FakeWin:
        def show(self) -> None:
            events.append("show")

    from PyQt6 import QtWidgets

    import pyexe_builder.ui.main_window as mw_mod

    monkeypatch.setattr(QtWidgets, "QApplication", _FakeApp)
    monkeypatch.setattr(mw_mod, "MainWindow", _FakeWin)
    assert pkg_main(["pyexe-builder"]) == 0
    assert events == [
        "app_init",
        "style:Fusion",
        "org:VoxDroid",
        "name:PyExe-Builder",
        "show",
        "exec",
    ]


def test_cli_handles_oserror_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = tmp_path / "app.py"
    script.write_text("print('hi')\n", encoding="utf-8")
    profile = save_profile(BuildConfig(script_path=str(script)), tmp_path / "p.json")

    def boom_version(*_args: object, **_kwargs: object) -> Path:
        raise OSError("read-only workdir")

    monkeypatch.setattr("pyexe_builder.core.cli.write_version_info_file", boom_version)
    out, err = io.StringIO(), io.StringIO()
    code = run_cli(["--build", str(profile)], stdout=out, stderr=err, platform_name="win32")
    assert code == 1
    assert "read-only workdir" in err.getvalue()
