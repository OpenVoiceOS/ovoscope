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
AT_START = "held at the start"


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
        self._releases = 0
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
            self._releases += 1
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
        if threading.current_thread() is self._worker:
            raise AssertionError(
                f"close() called by {self._worker.name}: the worker would "
                f"join itself")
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
                    seen = self._releases
                    self._cond.wait_for(lambda: self._releases != seen)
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

    A ``wait()`` on the test thread has the bound ``TIMEOUT``. A ``wait()``
    on another thread is the monitor of the plugin: it has no bound, because
    it ends when the test ends the process.
    """

    _pids = itertools.count(1000)

    def __init__(self, cmd: Any, kwargs: Dict[str, Any], popen: "FakePopen"):
        self.pid = next(self._pids)
        self.cmd = cmd
        self.kwargs = kwargs
        self.returncode: Optional[int] = None
        self.signals: List[int] = []
        # set by the first exit(), terminate() or kill()
        self.commanded = threading.Event()
        # set when a watcher stops at the hold, and it stays set
        self.at_hold = threading.Event()
        self._popen = popen
        self._cond = popen._cond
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
        with self._cond:
            self.returncode = code
            self._cond.notify_all()

    def exit(self, code: int) -> None:
        """End the process with ``code``. The first call wins."""
        with self._cond:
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
        with self._cond:
            code = self.returncode
            self._popen._note_wait(self, code is None)
        return self._seen_by_watcher(code)

    def wait(self, timeout: Optional[float] = None) -> int:
        """Block until the exit.

        Raises ``subprocess.TimeoutExpired`` when ``timeout`` elapses. The
        test thread without a ``timeout`` raises ``AssertionError`` after
        ``TIMEOUT``.
        """
        limit = timeout
        if limit is None and threading.current_thread() is self._popen._owner:
            limit = TIMEOUT
        with self._cond:
            self._popen._note_wait(self, True)
            exited = self._cond.wait_for(
                lambda: self.returncode is not None, limit)
            self._popen._note_wait(self, False)
            code = self.returncode
        if not exited:
            if timeout is None:
                raise AssertionError(
                    f"fake process {self.pid} did not exit within {TIMEOUT}s")
            raise subprocess.TimeoutExpired(self.cmd, timeout)
        return self._seen_by_watcher(code)

    def hold_watcher(self) -> None:
        """Hold the first thread other than the test thread that sees the
        exit through ``poll()`` or ``wait()``, until ``release_watcher()``."""
        self._holding = True

    def release_watcher(self) -> None:
        self._release.set()

    def _seen_by_watcher(self, code: Optional[int]) -> Optional[int]:
        thread = threading.current_thread()
        if code is None or thread is self._popen._owner:
            return code
        with self._cond:
            held = self._holding and not self.at_hold.is_set()
            if held:
                self.at_hold.set()
                self._popen._held[thread] = f"held at the exit of process {self.pid}"
                self._cond.notify_all()
        if held:
            released = self._release.wait(TIMEOUT)
            with self._cond:
                del self._popen._held[thread]
                self._cond.notify_all()
            if not released:
                raise AssertionError(
                    f"watcher of fake process {self.pid} was not released "
                    f"within {TIMEOUT}s")
        return code


class _PopenThread(threading.Thread):
    """A thread that tells its ``FakePopen`` when it starts and when it ends."""

    def __init__(self, popen: "FakePopen", *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._popen = popen
        self.ended = False

    def start(self) -> None:
        with self._popen._cond:
            self._popen.threads.append(self)
        super().start()

    def run(self) -> None:
        try:
            super().run()
        finally:
            with self._popen._cond:
                self.ended = True
                self._popen._cond.notify_all()


class FakePopen:
    """Stand-in for ``subprocess.Popen`` that records every process it makes.

    The thread that makes the ``FakePopen`` is the test thread.
    """

    def __init__(self) -> None:
        self.processes: List[FakeProcess] = []
        # each thread that thread() made and that was started
        self.threads: List[_PopenThread] = []
        # the next call raises it, once
        self.fail_next: Optional[BaseException] = None
        # set when a thread waits at the hold of the next start
        self.at_start_hold = threading.Event()
        self._owner = threading.current_thread()
        self._cond = threading.Condition()
        self._armed = False
        self._releases = 0
        self._ended = False
        # thread -> the running process that it waits for, or polled
        self._waits: Dict[threading.Thread, FakeProcess] = {}
        # thread -> where a hold keeps it
        self._held: Dict[threading.Thread, str] = {}

    def __call__(self, cmd: Any, **kwargs: Any) -> FakeProcess:
        thread = threading.current_thread()
        with self._cond:
            if thread is self._owner:
                if self._armed:
                    raise AssertionError(
                        "Popen was called on the test thread while a start "
                        "hold is armed: the plugin starts its process on the "
                        "thread of the caller, so no start can be held")
            else:
                self._waits.pop(thread, None)
                if self._armed:
                    self._hold_start(thread)
            if self.fail_next is not None:
                error, self.fail_next = self.fail_next, None
                raise error
            process = FakeProcess(cmd, kwargs, self)
            self.processes.append(process)
            if self._ended:
                process.exit(0)
            return process

    def _hold_start(self, thread: threading.Thread) -> None:
        """Wait for ``release_start()``. Hold ``_cond``."""
        self._armed = False
        seen = self._releases
        self._held[thread] = AT_START
        self.at_start_hold.set()
        self._cond.notify_all()
        released = self._cond.wait_for(
            lambda: self._releases != seen, TIMEOUT)
        del self._held[thread]
        self._cond.notify_all()
        if not released:
            raise AssertionError(
                f"the start of {thread.name} was not released within {TIMEOUT}s")

    def hold_next_start(self) -> None:
        """The next call on a thread other than the test thread waits for
        ``release_start()``. The calls after it do not wait."""
        with self._cond:
            self._armed = True
            self.at_start_hold.clear()

    def release_start(self) -> None:
        with self._cond:
            self._armed = False
            self._releases += 1
            self._cond.notify_all()

    def thread(self, *args: Any, **kwargs: Any) -> threading.Thread:
        """Stand-in for ``threading.Thread``. It makes a daemon thread."""
        kwargs["daemon"] = True
        return _PopenThread(self, *args, **kwargs)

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
        """Wait until each recorded thread, other than the caller, has ended
        or waits for a running process.

        A thread waits for a running process when it is in ``wait()`` of
        that process, or when its last call into the fakes was a ``poll()``
        that returned ``None``. A held thread is not quiet.
        """
        caller = threading.current_thread()

        def busy() -> List[_PopenThread]:
            return [t for t in self.threads if t is not caller and not t.ended
                    and not (t in self._waits and self._waits[t].running)]

        with self._cond:
            if not self._cond.wait_for(lambda: not busy(), TIMEOUT):
                raise AssertionError(
                    f"threads still run after {TIMEOUT}s: " + ", ".join(
                        f"{t.name} ({self._held.get(t, 'busy')})"
                        for t in busy()))

    def end_all(self) -> None:
        """Release the start hold and each watcher, end each process, join
        every thread. A process that is made later exits at once."""
        self.release_start()
        with self._cond:
            self._ended = True
            self._cond.wait_for(lambda: AT_START not in self._held.values(),
                                TIMEOUT)
        for process in self.processes:
            process.release_watcher()
            process.exit(0)
        for thread in [p.worker for p in self.processes] + self.threads:
            if thread is not threading.current_thread():
                _join(thread, "thread")

    def _note_wait(self, process: FakeProcess, waits: bool) -> None:
        """Record that the calling thread waits for ``process``, or that it
        does not. The test thread is not recorded. Hold ``_cond``."""
        thread = threading.current_thread()
        if thread is self._owner:
            return
        if waits:
            self._waits[thread] = process
        else:
            self._waits.pop(thread, None)
        self._cond.notify_all()
