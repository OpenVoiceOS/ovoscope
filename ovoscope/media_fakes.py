"""Fake players for MediaBackend plugin tests.

A real player answers on its own thread, ends a track when it chooses, and
never waits for the test. The fakes in this module do the same, and each wait
in them has the bound ``TIMEOUT``. ``PlayerThread`` is the callback thread of
a player that a plugin drives with verbs. ``FakePopen`` and ``FakeProcess``
replace the subprocess of a plugin that starts a player program.
"""
from __future__ import annotations

import collections
import itertools
import queue
import subprocess
import threading
import types
from typing import Any, Callable, Deque, Dict, List, Optional
from unittest import mock

from ovos_utils.log import LOG

TIMEOUT = 5.0


def _join(thread: threading.Thread, what: str) -> None:
    thread.join(TIMEOUT)
    if thread.is_alive():
        raise AssertionError(f"{what} {thread.name} still runs after {TIMEOUT}s")


class PlayerThread:
    """The callback thread of a fake player.

    It runs the posted jobs in order on one daemon worker thread, as the
    event thread of a real player does.
    """

    def __init__(self, name: str = "fake-player"):
        self.errors: List[Exception] = []
        # set while the worker waits at a hold with a job in hand
        self.at_hold = threading.Event()
        self._cond = threading.Condition()
        self._jobs: Deque[Callable[[], None]] = collections.deque()
        self._pending = 0
        self._held = False
        self._closed = False
        self._worker = threading.Thread(target=self._run, name=name, daemon=True)
        self._worker.start()

    def post(self, job: Callable[[], None]) -> None:
        """Queue ``job``. Returns at once."""
        with self._cond:
            if self._closed:
                raise RuntimeError(f"{self._worker.name} is closed")
            self._jobs.append(job)
            self._pending += 1
            self._cond.notify_all()

    def hold(self) -> None:
        """Stop the worker before the next job. A job may call it."""
        with self._cond:
            self._held = True

    def release(self) -> None:
        with self._cond:
            self._held = False
            self.at_hold.clear()
            self._cond.notify_all()

    def drain(self) -> None:
        """Release, then wait until every posted job ran."""
        if threading.current_thread() is self._worker:
            raise AssertionError(
                f"drain() called by {self._worker.name}: the worker would "
                f"wait for itself")
        self.release()
        with self._cond:
            if not self._cond.wait_for(lambda: self._pending == 0, TIMEOUT):
                raise AssertionError(
                    f"{self._pending} posted jobs of {self._worker.name} "
                    f"did not finish within {TIMEOUT}s")

    def close(self) -> None:
        """Release, run the jobs that remain, and end the worker."""
        with self._cond:
            if self._closed:
                return
            self._closed = True
        self.release()
        _join(self._worker, "player thread")

    def _run(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._jobs or self._closed)
                if not self._jobs:
                    return
                if self._held:
                    self.at_hold.set()
                    self._cond.wait_for(lambda: not self._held)
                job = self._jobs.popleft()
            try:
                job()
            except Exception as error:
                LOG.exception(f"job of {self._worker.name} failed")
                self.errors.append(error)
            finally:
                with self._cond:
                    self._pending -= 1
                    self._cond.notify_all()


class FakeProcess:
    """Stand-in for the object that ``subprocess.Popen`` returns.

    It runs until a test or the plugin ends it. It exits on its own thread:
    ``exit()``, ``terminate()`` and ``kill()`` only post the exit code, and a
    caller sees the exit through ``poll()`` or ``wait()``.

    ``owner`` is the test thread. Its ``wait()`` has the bound ``TIMEOUT``.
    A ``wait()`` on another thread is the monitor of the plugin: it has no
    bound, because it ends when the test ends the process.
    """

    _pids = itertools.count(1000)

    def __init__(self, cmd: Any, kwargs: Dict[str, Any],
                 owner: threading.Thread):
        self.pid = next(self._pids)
        self.cmd = cmd
        self.kwargs = kwargs
        self.returncode: Optional[int] = None
        self.signals: List[int] = []
        # set by the first exit(), terminate() or kill()
        self.commanded = threading.Event()
        # set when a watcher stops at the hold, and it stays set
        self.at_hold = threading.Event()
        self._owner = owner
        self._lock = threading.Lock()
        self._exited = threading.Condition()
        self._codes: queue.Queue = queue.Queue()
        self._holding = False
        self._release = threading.Event()
        self.worker = threading.Thread(target=self._run, daemon=True,
                                       name=f"fake-process-{self.pid}")
        self.worker.start()

    @property
    def running(self) -> bool:
        return not self.commanded.is_set()

    def _run(self) -> None:
        code = self._codes.get()
        with self._exited:
            self.returncode = code
            self._exited.notify_all()

    def exit(self, code: int) -> None:
        """End the process with ``code``. The first call wins."""
        with self._lock:
            if self.commanded.is_set():
                return
            self.commanded.set()
        self._codes.put(code)

    def terminate(self) -> None:
        self.exit(-15)

    def kill(self) -> None:
        self.exit(-9)

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)

    def poll(self) -> Optional[int]:
        with self._exited:
            code = self.returncode
        return self._seen_by_watcher(code)

    def wait(self, timeout: Optional[float] = None) -> int:
        """Block until the exit.

        Raises ``subprocess.TimeoutExpired`` when ``timeout`` elapses. The
        test thread without a ``timeout`` raises ``AssertionError`` after
        ``TIMEOUT``.
        """
        limit = timeout
        if limit is None and threading.current_thread() is self._owner:
            limit = TIMEOUT
        with self._exited:
            exited = self._exited.wait_for(
                lambda: self.returncode is not None, limit)
            code = self.returncode
        if not exited:
            if timeout is None:
                raise AssertionError(
                    f"fake process {self.pid} did not exit within {TIMEOUT}s")
            raise subprocess.TimeoutExpired(self.cmd, timeout)
        return self._seen_by_watcher(code)

    def hold_watcher(self) -> None:
        """Hold the first thread other than the test thread that sees the
        exit, until ``release_watcher()``. It is the monitor of the plugin."""
        self._holding = True

    def release_watcher(self) -> None:
        self._release.set()

    def _seen_by_watcher(self, code: Optional[int]) -> Optional[int]:
        if code is None or threading.current_thread() is self._owner:
            return code
        with self._lock:
            held = self._holding and not self.at_hold.is_set()
            if held:
                self.at_hold.set()
        if held and not self._release.wait(TIMEOUT):
            raise AssertionError(
                f"watcher of fake process {self.pid} was not released "
                f"within {TIMEOUT}s")
        return code


class FakePopen:
    """Stand-in for ``subprocess.Popen`` that records every process it makes.

    The thread that makes the ``FakePopen`` is the test thread.
    """

    def __init__(self) -> None:
        self.processes: List[FakeProcess] = []
        self.threads: List[threading.Thread] = []
        # the next call raises it, once
        self.fail_next: Optional[BaseException] = None
        self._owner = threading.current_thread()

    def __call__(self, cmd: Any, **kwargs: Any) -> FakeProcess:
        if self.fail_next is not None:
            error, self.fail_next = self.fail_next, None
            raise error
        process = FakeProcess(cmd, kwargs, self._owner)
        self.processes.append(process)
        return process

    def thread(self, *args: Any, **kwargs: Any) -> threading.Thread:
        """Stand-in for ``threading.Thread`` that records the thread."""
        kwargs.setdefault("daemon", True)
        thread = threading.Thread(*args, **kwargs)
        self.threads.append(thread)
        return thread

    def patch(self, module: types.ModuleType) -> Any:
        """Give ``module`` copies of ``subprocess`` and ``threading`` with
        this ``Popen`` and ``self.thread``. Returns the started patcher."""
        patcher = mock.patch.multiple(
            module,
            subprocess=types.SimpleNamespace(
                **{**vars(subprocess), "Popen": self}),
            threading=types.SimpleNamespace(
                **{**vars(threading), "Thread": self.thread}))
        patcher.start()
        return patcher

    def settle(self) -> None:
        """Join each thread that can still report.

        The monitor of a running process waits for it, so it is not joined.
        """
        ended = self.threads[:-1]
        if self.processes and not self.processes[-1].running:
            ended = self.threads
        for thread in ended:
            if thread is not threading.current_thread():
                _join(thread, "thread")

    def end_all(self) -> None:
        """Release each watcher, end each process, join every thread."""
        for process in self.processes:
            process.release_watcher()
            process.exit(0)
        for thread in [p.worker for p in self.processes] + self.threads:
            if thread is not threading.current_thread():
                _join(thread, "thread")
