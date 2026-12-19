from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from pyexe_builder.core.command import resolve_python_executable
from pyexe_builder.core.models import BuildResult, BuildStatus
from pyexe_builder.core.validation import is_safe_package_spec

LogCallback = Callable[[str, str], None]

_STRIPPED_ENV_KEYS = frozenset(
    {
        "PYTHONPATH",
        "PYTHONSTARTUP",
        "PYTHONHOME",
        "PYTHONINSPECT",
        "PYTHONEXECUTABLE",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "LD_AUDIT",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
        "DYLD_FRAMEWORK_PATH",
    }
)


def _sanitized_env(*, strip_pip: bool = False) -> dict[str, str]:
    """Return a copy of os.environ with Python/loader hijack variables removed."""
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper in _STRIPPED_ENV_KEYS:
            continue
        if strip_pip and upper.startswith("PIP_"):
            continue
        env[key] = value
    env["PYTHONSAFEPATH"] = "1"
    return env


def _terminate_process_tree(proc: subprocess.Popen[str], *, force: bool = False) -> None:
    """Terminate a subprocess and its process group without raising on already-exited PIDs."""
    try:
        if os.name == "nt":
            if force:
                taskkill = shutil.which("taskkill")
                if taskkill:
                    subprocess.run(
                        [taskkill, "/T", "/F", "/PID", str(proc.pid)],
                        capture_output=True,
                        check=False,
                        timeout=5,
                    )
                else:
                    proc.kill()
            else:
                ctrl_break = getattr(signal, "CTRL_BREAK_EVENT", None)
                if ctrl_break is not None:
                    try:
                        os.kill(proc.pid, ctrl_break)
                        return
                    except OSError:
                        pass
                proc.terminate()
        else:
            sig = getattr(signal, "SIGKILL", signal.SIGTERM) if force else signal.SIGTERM
            getpgid = getattr(os, "getpgid", None)
            killpg = getattr(os, "killpg", None)
            try:
                if callable(getpgid) and callable(killpg):
                    killpg(getpgid(proc.pid), sig)
                elif force:
                    proc.kill()
                else:
                    proc.terminate()
            except (ProcessLookupError, PermissionError, OSError):
                if force:
                    proc.kill()
                else:
                    proc.terminate()
    except (ProcessLookupError, PermissionError, OSError, subprocess.SubprocessError):
        pass


class SubprocessBuildRunner:
    """Thread-safe, cancellable subprocess runner with process-group cleanup."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._cancelled = False

    def reset(self) -> None:
        """Reset cancellation state before starting a new build."""
        with self._lock:
            self._cancelled = False
            self._process = None

    @property
    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def cancel(self) -> None:
        """Request immediate cancellation without blocking the caller (safe on GUI thread)."""
        with self._lock:
            self._cancelled = True
            proc = self._process

        if proc is None or proc.poll() is not None:
            return

        _terminate_process_tree(proc, force=False)

        def _escalate() -> None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                _terminate_process_tree(proc, force=True)
            except OSError:
                pass

        threading.Thread(target=_escalate, daemon=True).start()

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path | None = None,
        on_log: LogCallback | None = None,
        output_dir: Path | None = None,
    ) -> BuildResult:
        """Execute command and stream combined stdout/stderr lines to on_log."""
        start = time.monotonic()

        with self._lock:
            if self._cancelled:
                return BuildResult(
                    status=BuildStatus.CANCELLED,
                    return_code=-1,
                    duration_seconds=0.0,
                    command=tuple(command),
                    output_dir=output_dir,
                    error_message="Build cancelled before launch.",
                )

        popen_kwargs: dict[str, object] = {
            "cwd": str(cwd) if cwd is not None else None,
            "env": _sanitized_env(),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            popen_kwargs["start_new_session"] = True

        try:
            proc = subprocess.Popen(list(command), **popen_kwargs)  # type: ignore[call-overload]
        except OSError as exc:
            return BuildResult(
                status=BuildStatus.FAILED,
                return_code=-1,
                duration_seconds=time.monotonic() - start,
                command=tuple(command),
                output_dir=output_dir,
                error_message=f"Failed to launch build process: {exc}",
            )

        with self._lock:
            self._process = proc
            cancelled_during_spawn = self._cancelled

        if cancelled_during_spawn:
            _terminate_process_tree(proc, force=True)

        return_code = -1
        try:
            if proc.stdout is not None:
                try:
                    for raw_line in proc.stdout:
                        line = raw_line.rstrip("\r\n")
                        if line and on_log is not None:
                            on_log(line, _infer_log_level(line))
                finally:
                    proc.stdout.close()
            return_code = proc.wait()
        finally:
            if proc.poll() is None:
                _terminate_process_tree(proc, force=True)
                try:
                    return_code = proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    return_code = -1
            with self._lock:
                self._process = None

        duration = time.monotonic() - start
        if self.is_cancelled:
            return BuildResult(
                status=BuildStatus.CANCELLED,
                return_code=return_code,
                duration_seconds=duration,
                command=tuple(command),
                output_dir=output_dir,
                error_message="Build cancelled by user.",
            )

        if return_code == 0:
            return BuildResult(
                status=BuildStatus.SUCCESS,
                return_code=0,
                duration_seconds=duration,
                command=tuple(command),
                output_dir=output_dir,
            )

        return BuildResult(
            status=BuildStatus.FAILED,
            return_code=return_code,
            duration_seconds=duration,
            command=tuple(command),
            output_dir=output_dir,
            error_message=f"PyInstaller exited with code {return_code}.",
        )


def _infer_log_level(line: str) -> str:
    upper = line.upper()
    if "ERROR:" in upper or "TRACEBACK" in upper or "CRITICAL:" in upper:
        return "ERROR"
    if "WARNING:" in upper or "WARN:" in upper:
        return "WARNING"
    if "DEBUG:" in upper:
        return "DEBUG"
    return "INFO"


def install_requirements_subprocess(
    deps: Sequence[str],
    *,
    python_executable: str | None = None,
    on_log: LogCallback | None = None,
    cancel_check: Callable[[], bool] | None = None,
    timeout_seconds: float = 300.0,
) -> tuple[bool, list[str]]:
    """Install explicitly approved PyPI dependencies via cancellable pip subprocess."""
    py_exe = resolve_python_executable(python_executable or "")
    failed: list[str] = []
    env = _sanitized_env(strip_pip=True)
    for dep in deps:
        if cancel_check is not None and cancel_check():
            if on_log is not None:
                on_log("Dependency installation cancelled.", "WARNING")
            return False, failed
        if not is_safe_package_spec(dep):
            failed.append(dep)
            if on_log is not None:
                on_log(f"Rejected unsafe pip requirement: {dep}", "ERROR")
            continue

        cmd = [py_exe, "-m", "pip", "install", "--", dep]
        if on_log is not None:
            on_log(f"Installing dependency: {dep}", "INFO")

        popen_kwargs: dict[str, object] = {
            "env": env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            popen_kwargs["start_new_session"] = True

        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)  # type: ignore[call-overload]
        except OSError as exc:
            failed.append(dep)
            if on_log is not None:
                on_log(f"Failed to install {dep}: {exc}", "ERROR")
            continue

        deadline = time.monotonic() + timeout_seconds
        cancelled = False
        timed_out = False
        stdout_text = ""
        stderr_text = ""
        while True:
            try:
                stdout_text, stderr_text = proc.communicate(timeout=0.05)
                break
            except subprocess.TimeoutExpired:
                if cancel_check is not None and cancel_check():
                    _terminate_process_tree(proc, force=True)
                    cancelled = True
                    stdout_text, stderr_text = proc.communicate()
                    break
                if time.monotonic() >= deadline:
                    _terminate_process_tree(proc, force=True)
                    timed_out = True
                    stdout_text, stderr_text = proc.communicate()
                    break
        if cancelled:
            if on_log is not None:
                on_log("Dependency installation cancelled.", "WARNING")
            return False, failed
        if timed_out:
            failed.append(dep)
            if on_log is not None:
                on_log(f"Failed to install {dep}: timed out after {timeout_seconds}s", "ERROR")
            continue

        if proc.returncode != 0:
            failed.append(dep)
            if on_log is not None:
                detail = (stderr_text or stdout_text).strip() or "pip error"
                on_log(f"Failed to install {dep}: {detail}", "ERROR")
    return len(failed) == 0, failed
