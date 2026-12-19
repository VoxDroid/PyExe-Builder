from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from pyexe_builder.core.command import build_pyinstaller_command
from pyexe_builder.core.models import BuildConfig, BuildStatus
from pyexe_builder.core.runner import (
    SubprocessBuildRunner,
    _infer_log_level,
    install_requirements_subprocess,
)


def test_runner_success_and_log_streaming(tmp_path: Path) -> None:
    runner = SubprocessBuildRunner()
    logs: list[tuple[str, str]] = []
    cmd = [
        sys.executable,
        "-c",
        (
            "print('INFO: starting'); "
            "print('WARNING: minor'); "
            "print('ERROR: sample'); "
            "print('DEBUG: detail')"
        ),
    ]
    result = runner.run(cmd, cwd=tmp_path, on_log=lambda msg, lvl: logs.append((msg, lvl)))
    assert result.status == BuildStatus.SUCCESS
    assert result.return_code == 0
    assert any(lvl == "INFO" for _, lvl in logs)
    assert any(lvl == "WARNING" for _, lvl in logs)
    assert any(lvl == "ERROR" for _, lvl in logs)
    assert any(lvl == "DEBUG" for _, lvl in logs)


def test_infer_log_level_variants() -> None:
    assert _infer_log_level("CRITICAL: fatal") == "ERROR"
    assert _infer_log_level("Traceback (most recent call last):") == "ERROR"
    assert _infer_log_level("warn: heads up") == "WARNING"
    assert _infer_log_level("debug: trace") == "DEBUG"
    assert _infer_log_level("normal message") == "INFO"


def test_runner_failure_and_launch_error(tmp_path: Path) -> None:
    runner = SubprocessBuildRunner()
    res = runner.run([sys.executable, "-c", "import sys; sys.exit(3)"], cwd=tmp_path)
    assert res.status == BuildStatus.FAILED
    assert res.return_code == 3

    bad = runner.run(["/nonexistent_binary_pyexe_test_12345"], cwd=tmp_path)
    assert bad.status == BuildStatus.FAILED
    assert bad.return_code == -1
    assert "Failed to launch" in bad.error_message


def test_runner_prelaunch_cancel_and_reset(tmp_path: Path) -> None:
    runner = SubprocessBuildRunner()
    runner.cancel()
    res = runner.run([sys.executable, "-c", "print('should not run')"], cwd=tmp_path)
    assert res.status == BuildStatus.CANCELLED
    assert "before launch" in res.error_message

    runner.reset()
    res2 = runner.run([sys.executable, "-c", "print('ok')"], cwd=tmp_path)
    assert res2.status == BuildStatus.SUCCESS


def test_runner_live_cancel_is_nonblocking(tmp_path: Path) -> None:
    runner = SubprocessBuildRunner()
    runner.cancel()  # Safe no-op when no process is running
    runner.reset()

    def _cancel_soon() -> None:
        time.sleep(0.25)
        t0 = time.monotonic()
        runner.cancel()
        assert time.monotonic() - t0 < 1.0

    thread = threading.Thread(target=_cancel_soon)
    thread.start()
    res = runner.run([sys.executable, "-c", "import time; time.sleep(10)"], cwd=tmp_path)
    thread.join()
    assert res.status == BuildStatus.CANCELLED


def test_install_requirements_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    seen_cmds: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        seen_cmds.append(cmd)
        if cmd[-1] == "goodpkg":
            return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")
        if cmd[-1] == "timeoutpkg":
            raise subprocess.TimeoutExpired(cmd, timeout=1)
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not found")

    monkeypatch.setattr(subprocess, "run", fake_run)
    logs: list[tuple[str, str]] = []

    ok, failed = install_requirements_subprocess(
        ["goodpkg", "--extra-index-url=https://evil.example", "badpkg", "timeoutpkg"],
        python_executable="/usr/bin/python3",
        on_log=lambda m, lvl: logs.append((m, lvl)),
    )
    assert not ok
    assert failed == ["--extra-index-url=https://evil.example", "badpkg", "timeoutpkg"]
    assert ["/usr/bin/python3", "-m", "pip", "install", "--", "goodpkg"] in seen_cmds
    assert any("Rejected unsafe pip flag" in msg for msg, _ in logs)

    # Cancel check aborts immediately
    ok_cancel, _ = install_requirements_subprocess(
        ["goodpkg"],
        cancel_check=lambda: True,
        on_log=lambda m, lvl: logs.append((m, lvl)),
    )
    assert not ok_cancel


def test_end_to_end_pyinstaller_build(tmp_path: Path) -> None:
    """Real end-to-end PyInstaller build and execution of a minimal script with --add-data."""
    script = tmp_path / "hello_e2e.py"
    data = tmp_path / "msg.txt"
    data.write_text("E2E_PAYLOAD_OK", encoding="utf-8")
    script.write_text(
        "import sys, pathlib\n"
        "base = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).parent))\n"
        "print((base / 'msg.txt').read_text(encoding='utf-8').strip())\n",
        encoding="utf-8",
    )
    dist_dir = tmp_path / "dist"
    work_dir = tmp_path / "work"
    cfg = BuildConfig(
        script_path=str(script),
        output_dir=str(dist_dir),
        work_dir=str(work_dir),
        app_name="hello_e2e",
        one_file=True,
        no_console=False,
        clean=True,
        data_files=("msg.txt:.",),
    )
    cmd, warnings = build_pyinstaller_command(cfg)
    assert warnings == []
    runner = SubprocessBuildRunner()
    result = runner.run(cmd, cwd=tmp_path, output_dir=dist_dir)
    assert result.status == BuildStatus.SUCCESS, result.error_message

    exe_name = "hello_e2e.exe" if sys.platform == "win32" else "hello_e2e"
    built = dist_dir / exe_name
    assert built.is_file()
    proc = subprocess.run([str(built)], capture_output=True, text=True, check=True, timeout=30)
    assert proc.stdout.strip() == "E2E_PAYLOAD_OK"


def test_runner_terminate_process_tree_and_edge_branches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import os
    import shutil

    from pyexe_builder.core.runner import _terminate_process_tree

    class FakeProc:
        def __init__(self, pid: int = 99999) -> None:
            self.pid = pid
            self.terminated = False
            self.killed = False
            self.stdout = None
            self._polled: int | None = None

        def terminate(self) -> None:
            self.terminated = True

        def kill(self) -> None:
            self.killed = True

        def poll(self) -> int | None:
            return self._polled

        def wait(self, timeout: float | None = None) -> int:
            if timeout is not None:
                raise subprocess.TimeoutExpired(["fake"], timeout)
            self._polled = 0
            return 0

    # Windows non-force and force paths
    fp = FakeProc()
    monkeypatch.setattr(os, "name", "nt")
    _terminate_process_tree(fp, force=False)  # type: ignore[arg-type]
    assert fp.terminated
    ran_taskkill: list[list[str]] = []
    monkeypatch.setattr(shutil, "which", lambda _n: "/bin/taskkill")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **_kw: ran_taskkill.append(cmd))
    _terminate_process_tree(fp, force=True)  # type: ignore[arg-type]
    assert ran_taskkill and ran_taskkill[0][0] == "/bin/taskkill"

    # Windows force when taskkill is absent
    monkeypatch.setattr(shutil, "which", lambda _n: None)
    _terminate_process_tree(fp, force=True)  # type: ignore[arg-type]

    # POSIX killpg fallback to terminate/kill on OSError
    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setattr(
        os, "getpgid", lambda _pid: (_ for _ in ()).throw(ProcessLookupError()), raising=False
    )
    monkeypatch.setattr(os, "killpg", lambda _pg, _sig: None, raising=False)
    fp2 = FakeProc()
    _terminate_process_tree(fp2, force=False)  # type: ignore[arg-type]
    assert fp2.terminated
    _terminate_process_tree(fp2, force=True)  # type: ignore[arg-type]
    assert fp2.killed

    # POSIX when getpgid/killpg unavailable
    monkeypatch.setattr(os, "getpgid", None, raising=False)
    fp3 = FakeProc()
    _terminate_process_tree(fp3, force=False)  # type: ignore[arg-type]
    assert fp3.terminated
    _terminate_process_tree(fp3, force=True)  # type: ignore[arg-type]
    assert fp3.killed

    # Exception swallowed cleanly
    class BoomProc(FakeProc):
        def terminate(self) -> None:
            raise OSError("gone")

    _terminate_process_tree(BoomProc(), force=False)  # type: ignore[arg-type]

    # install_requirements_subprocess without on_log callback
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **_kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr=""),
    )
    ok_nolog, failed_nolog = install_requirements_subprocess(["--bad", "pkg"])
    assert not ok_nolog
    assert failed_nolog == ["--bad", "pkg"]
    ok_cancel_nolog, _ = install_requirements_subprocess(["pkg"], cancel_check=lambda: True)
    assert not ok_cancel_nolog
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **_kw: (_ for _ in ()).throw(OSError("no pip")),
    )
    ok_err_nolog, _ = install_requirements_subprocess(["pkg"])
    assert not ok_err_nolog

    # Cancelled during spawn + stdout=None + poll() is None cleanup in finally
    runner = SubprocessBuildRunner()
    spawn_proc = FakeProc()

    def fake_popen(*_args: object, **_kwargs: object) -> FakeProc:
        runner._cancelled = True
        return spawn_proc

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    res = runner.run(["fake"], cwd=tmp_path)
    assert res.status == BuildStatus.CANCELLED

    # cancel() escalation thread path when proc.wait raises TimeoutExpired / OSError
    runner2 = SubprocessBuildRunner()
    runner2._process = FakeProc()  # type: ignore[assignment]
    runner2.cancel()
    time.sleep(0.05)

    class OSErrWaitProc(FakeProc):
        def wait(self, timeout: float | None = None) -> int:
            raise OSError("wait failed")

    runner3 = SubprocessBuildRunner()
    runner3._process = OSErrWaitProc()  # type: ignore[assignment]
    runner3.cancel()
    time.sleep(0.05)

    # Finally cleanup when proc is still alive (poll() is None) and wait times out
    class StuckProc(FakeProc):
        def wait(self, timeout: float | None = None) -> int:
            if timeout is not None:
                raise subprocess.TimeoutExpired(["stuck"], timeout)
            raise RuntimeError("boom during wait")

    runner4 = SubprocessBuildRunner()
    monkeypatch.setattr(subprocess, "Popen", lambda *_a, **_kw: StuckProc())
    with pytest.raises(RuntimeError, match="boom during wait"):
        runner4.run(["stuck"], cwd=tmp_path)

    # Windows creationflags branch in run()
    monkeypatch.setattr(os, "name", "nt")
    runner5 = SubprocessBuildRunner()
    monkeypatch.setattr(subprocess, "Popen", lambda *_a, **_kw: FakeProc())
    assert runner5.run(["win_fake"], cwd=tmp_path).status == BuildStatus.SUCCESS
