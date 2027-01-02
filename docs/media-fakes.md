# Media fakes

<!-- agent-hint
covers: ovoscope.media_fakes, PlayerThread, FakePopen and FakeProcess
source: ovoscope/media_fakes.py, test/unittests/test_media_fakes.py
generated: no
verify: python3 docs/check_examples.py
see: media-backend-conformance.md
-->

`ovoscope.media_fakes` has two fake players for the tests of a MediaBackend plugin. `PlayerThread` is the callback thread of a player that the plugin drives with verbs. `FakePopen` and `FakeProcess` replace the subprocess of a plugin that starts a player program. Use them in the driver of `MediaBackendConformanceHarness` (see [media-backend-conformance.md](media-backend-conformance.md)).

A real player answers on its own thread, ends a track when it chooses, and does not wait for the test. The fakes do the same. They have these properties:

- A fake answers on a thread that is not the caller's thread.
- No result depends on a timed wait. A caller waits on an `Event` or a `Condition` with the bound `TIMEOUT` (5 seconds): the test thread, `settle()`, `drain()`, `close()`, `end_all()`, a start that `FakePopen` holds and a watcher that `FakeProcess` holds. A wait that times out raises `AssertionError` with a message that names what did not happen. A worker that waits for work has no bound, and it is a daemon thread. The worker of a `PlayerThread` at a hold has no bound too: `release()`, `drain()` and `close()` end the hold.
- A worker thread never joins itself.
- Each thread is a daemon thread, and `end_all()` and `close()` end every thread, also after a failed test.

The constant `ovoscope.media_fakes.TIMEOUT` holds that bound.

## PlayerThread

`PlayerThread(name="fake-player")` starts one daemon worker thread. The plugin calls the verbs of the fake player. Each verb calls `post(job)` and returns at once. The worker runs the jobs in order, and each job calls back into the plugin, as the event thread of a real player does.

| Name | Description |
|---|---|
| `post(job)` | Queues `job`, a function with no arguments. Returns at once. Raises `RuntimeError` after `close()`. |
| `hold()` | The worker stops before the next job. A job can call it: the worker then stops before the job after it. |
| `at_hold` | An `Event`. It is set while the worker waits at a hold with a job in hand. `release()` clears it. |
| `release()` | Ends the hold. |
| `drain()` | Calls `release()`, then waits until every posted job ran. Raises `AssertionError` after `TIMEOUT`. Raises `AssertionError` at once when the worker calls it, because the worker cannot wait for itself. |
| `close()` | Calls `release()`, runs the jobs that remain, ends the worker and joins it. Raises `AssertionError` when the worker still runs after `TIMEOUT`. A second call does nothing. Raises `AssertionError` at once when the worker calls it. |
| `errors` | A list with each exception that a job raised. The worker logs the exception and runs the next job. |

Read `errors` at the end of a test. A job that raised does not fail the test by itself.

## FakePopen and FakeProcess

`FakePopen` replaces `subprocess.Popen`. The thread that makes the `FakePopen` is the test thread. Each call makes a `FakeProcess`, and the object records it.

A `FakeProcess` has no `stdin`, `stdout` or `communicate()`, so it does not replace a process that the plugin talks to through pipes. It runs until a test or the plugin ends it. It exits on its own thread. `exit()`, `terminate()` and `kill()` only post the exit code. A caller sees the exit through `poll()` or `wait()`.

| `FakePopen` name | Description |
|---|---|
| `processes` | The list of each `FakeProcess` that the object made. |
| `threads` | The list of each thread that `thread()` made and that was started. |
| `fail_next` | An exception. The next call raises it, and `fail_next` becomes `None`. A held call raises it after the release. |
| `hold_next_start()` | The next call on a thread other than the test thread sets `at_start_hold` and waits for `release_start()`, up to `TIMEOUT`. The calls after it do not wait. A call on the test thread while the hold is armed raises `AssertionError` at once and keeps the hold. |
| `release_start()` | Ends the hold. The held call then goes on: it raises `fail_next` or makes the process. |
| `at_start_hold` | An `Event`. A held call sets it. |
| `__call__(cmd, **kwargs)` | Makes a `FakeProcess`. |
| `thread(*args, **kwargs)` | Stand-in for `threading.Thread`. It records the thread and makes it a daemon thread. |
| `patch(module)` | Gives `module` copies of `subprocess` and `threading`. The copy of `subprocess` has this object as `Popen`. The copy of `threading` has `thread` as `Thread`. Each other name stays, for example `subprocess.DEVNULL` and `threading.Event`. The module must call `subprocess.Popen` and `threading.Thread` through these names (`import subprocess`, `import threading`). For a module that has `from threading import Thread`, use `mock.patch.object(module, "Thread", popen.thread)`, and likewise for `Popen`. A test covers both forms. Returns the started patcher. The caller stops it. |
| `settle()` | Waits until each recorded thread, other than the caller, has ended or waits for a running process. A thread waits for a running process when it is in `wait()` of that process, or when its last call was a `poll()` that returned `None`. A held thread is not quiet. A thread that polled `None` counts as waiting until its next call into the fakes, so `settle()` can return before a report that such a thread makes without another call. A recorded thread that lives as long as the backend makes `settle()` and `end_all()` fail after `TIMEOUT`: patch only the module that starts the threads of each track, or do not record that thread. Raises `AssertionError` after `TIMEOUT`. The message names each thread that still runs and where it is held. |
| `end_all()` | Releases the start hold and each held watcher, calls `exit(0)` on each process, and joins each recorded thread and each process worker. A process that a thread makes after `end_all()` exits at once with code 0. Raises `AssertionError` when a thread still runs after `TIMEOUT`. |

| `FakeProcess` name | Description |
|---|---|
| `pid` | A unique number. |
| `cmd`, `kwargs` | The arguments of the call. |
| `returncode` | `None` while the process runs. |
| `signals` | The list of each argument of `send_signal()`. |
| `commanded` | An `Event`. The first `exit()`, `terminate()` or `kill()` sets it. |
| `running` | `True` until an exit is commanded. |
| `exit(code)` | Ends the process. The first call wins. |
| `terminate()`, `kill()` | `exit(-15)` and `exit(-9)`. |
| `poll()` | `None` while the process runs, then the exit code. |
| `wait(timeout=None)` | Waits for the exit. On the test thread, it raises `AssertionError` after `TIMEOUT`. On another thread, it has no bound of its own, because that thread is the monitor of the plugin and it ends when the test ends the process. A `timeout` that elapses raises `subprocess.TimeoutExpired`. |
| `hold_watcher()` | The first thread other than the test thread that sees the exit through `poll()` or `wait()` sets `at_hold` and blocks. |
| `release_watcher()` | Ends that block. A block that lasts longer than `TIMEOUT` raises `AssertionError` in the blocked thread. |
| `at_hold` | An `Event`. The blocked watcher sets it, and it stays set. |

`hold_watcher()` makes this situation: the monitor of the old track saw the end of its process and has not reported it, and the next `play()` starts. Call `hold_watcher()` and `exit(0)` on the old process, wait for `at_hold`, start the next track, then call `release_watcher()`.

## Example: a plugin that starts a player process

The monitor thread of `ProcessBackend` starts the process, waits for it, and reports its end through `report_track_end()`. The driver patches the test module, so the backend uses `FakePopen`.

`ProcessBackend` holds its own lock while it reports, to keep the example short. Do not copy this into a plugin: `MediaBackend.report` states that a plugin MUST NOT hold a lock of its own across `report()` or `report_track_end()`.

```python
import signal
import subprocess
import sys
import threading

from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent

from ovoscope.media_backend import MediaBackendConformanceHarness
from ovoscope.media_fakes import FakePopen


class ProcessBackend(AudioPlayerBackend):
    """Plays each track in a player process. A monitor thread starts the
    process, waits for it and reports its end."""

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.uri = None
        self._lock = threading.RLock()
        self._generation = 0
        self._playing_uri = None
        self._process = None

    def supported_uris(self):
        return ["file"]

    def load_track(self, uri, metadata=None):
        self.uri = uri
        return True

    def play(self):
        with self._lock:
            replaced = self._process
            self._generation += 1
            self._playing_uri, self._process = self.uri, None
            args = (self.uri, self._generation)
        if replaced is not None:
            replaced.terminate()
        threading.Thread(target=self._monitor, args=args, daemon=True).start()

    def _monitor(self, uri, generation):
        try:
            process = subprocess.Popen(["fake-player", uri])
        except OSError as error:
            with self._lock:
                if generation == self._generation:
                    self._playing_uri = None
                    self.report_track_end(uri, error)
            return
        with self._lock:
            if generation != self._generation:
                process.terminate()  # stopped or replaced before it started
                return
            self._process = process
            self.report(PlaybackEvent.TRACK_START, uri=uri)
        code = process.wait()
        error = f"exit code {code}" if code > 0 else None
        with self._lock:
            if generation == self._generation:
                self._playing_uri = self._process = None
                self.report_track_end(uri, error)
            elif code != -15:  # the end of a replaced track, reported late
                if error:
                    self.report(PlaybackEvent.ERROR, uri=uri, error=error)
                else:
                    self.report(PlaybackEvent.END_OF_MEDIA, uri=uri)

    def _stop(self):
        with self._lock:
            process = self._process
            if self._playing_uri is None or (
                    process is not None and not process.running):
                return False
            uri = self._playing_uri
            self._generation += 1
            self._playing_uri = self._process = None
            if process is not None:
                process.terminate()
            self.report(PlaybackEvent.STOPPED, uri=uri)
            return True

    def pause(self):
        self._process.send_signal(signal.SIGSTOP)
        self.report(PlaybackEvent.PAUSED, uri=self._playing_uri)

    def resume(self):
        self._process.send_signal(signal.SIGCONT)
        self.report(PlaybackEvent.RESUMED, uri=self._playing_uri)


class TestProcessBackend(MediaBackendConformanceHarness):
    SUPPORTS_PAUSE = True
    SUPPORTS_FAILED_START = True
    SUPPORTS_LATE_EVENT = True
    LATE_EVENT_IS_REPORTED = True
    REQUIRE_STOPPED = True
    REQUIRE_PAUSED = True
    CHECK_FAILED_START_ORDER = True
    CHECK_RESUME_NO_TRACK_START = True
    CHECK_STOP_WHILE_PAUSED = True
    CHECK_FAILED_START_WHILE_PLAYING = True
    CHECK_REPLAY = True
    CHECK_STOP_BEFORE_START = True
    # SUPPORTS_TRACK_ERROR keeps its default, True.

    def setUp(self):
        self.popen = FakePopen()
        self.late_end = False
        self.addCleanup(self.popen.patch(sys.modules[__name__]).stop)
        super().setUp()
        # after setUp, so that it runs before the shutdown of the backend
        self.addCleanup(self.popen.end_all)

    def make_backend(self):
        return ProcessBackend()

    def finish_track(self):
        self.popen.processes[-1].exit(0)

    def fail_track(self):
        self.popen.processes[-1].exit(1)

    def fail_next_start(self):
        self.popen.fail_next = FileNotFoundError("fake-player")

    def start(self, uri):
        """In a late-end test, the monitor of track A has seen its exit and
        has not reported when track B starts."""
        if self.late_end and uri == self.uri_b:
            first = self.popen.processes[-1]
            first.hold_watcher()
            first.exit(0)
            self.assertTrue(first.at_hold.wait(self.event_timeout),
                            "the monitor of track A did not see the exit")
        return super().start(uri)

    def late_event_from(self, uri):
        self.popen.processes[0].release_watcher()

    def hold_next_start(self):
        self.popen.hold_next_start()

    def release_start(self):
        self.popen.release_start()

    def settle(self):
        self.popen.settle()

    def test_late_event_carries_earlier_uri(self):
        self.late_end = True
        super().test_late_event_carries_earlier_uri()
```

## Example: a plugin that drives a player with verbs

`FakePlayer` returns from each verb at once. Its effect and its callback run on a `PlayerThread`, and the callbacks reach the backend on that thread. The driver holds and releases the next start with `hold()` and `release()`, and `settle()` calls `drain()`.

```python
from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent

from ovoscope.media_backend import MediaBackendConformanceHarness
from ovoscope.media_fakes import PlayerThread


class FakePlayer:
    """A device that the plugin drives with verbs. Each verb returns at once.
    Its effect and its callback run on the player thread."""

    def __init__(self):
        self.thread = PlayerThread("toy-player")
        self.listener = None
        self.uri = None
        self.fail_next = False

    def play(self, uri):
        self.thread.post(lambda: self._play(uri))

    def _play(self, uri):
        if self.fail_next:
            self.fail_next = False
            self.listener.on_ended(uri, "cannot play")
            return
        self.uri = uri
        self.listener.on_started(uri)

    def stop(self):
        self.thread.post(self._stop)

    def _stop(self):
        uri, self.uri = self.uri, None
        if uri is not None:
            self.listener.on_stopped(uri)

    def pause(self):
        self.thread.post(lambda: self.listener.on_paused(self.uri))

    def resume(self):
        self.thread.post(lambda: self.listener.on_resumed(self.uri))

    def finish(self, error=None):
        """The current track ends by itself."""
        self.thread.post(lambda: self._finish(error))

    def _finish(self, error):
        uri, self.uri = self.uri, None
        self.listener.on_ended(uri, error)

    def late_end(self, uri):
        """The device reports the end of a track that it replaced."""
        self.thread.post(lambda: self.listener.on_ended(uri, None))


class CallbackBackend(AudioPlayerBackend):
    """Drives a FakePlayer and reports from its callbacks."""

    def __init__(self, player, config=None, bus=None):
        super().__init__(config, bus)
        self.player = player
        player.listener = self
        self.uri = None
        self.requested = None  # the track that started and has not ended

    def supported_uris(self):
        return ["file"]

    def load_track(self, uri, metadata=None):
        self.uri = uri
        return True

    def play(self):
        self.requested = self.uri
        self.player.play(self.uri)

    def _stop(self):
        if self.requested is None:
            return False
        self.player.stop()
        return True

    def pause(self):
        self.player.pause()

    def resume(self):
        self.player.resume()

    # callbacks, on the player thread

    def on_started(self, uri):
        self.report(PlaybackEvent.TRACK_START, uri=uri)

    def on_stopped(self, uri):
        if uri == self.requested:
            self.requested = None
        self.report(PlaybackEvent.STOPPED, uri=uri)

    def on_paused(self, uri):
        self.report(PlaybackEvent.PAUSED, uri=uri)

    def on_resumed(self, uri):
        self.report(PlaybackEvent.RESUMED, uri=uri)

    def on_ended(self, uri, error=None):
        if uri == self.requested:
            self.requested = None
            self.report_track_end(uri, error)
        elif error:
            self.report(PlaybackEvent.ERROR, uri=uri, error=error)
        else:
            self.report(PlaybackEvent.END_OF_MEDIA, uri=uri)


class TestCallbackBackend(MediaBackendConformanceHarness):
    SUPPORTS_PAUSE = True
    SUPPORTS_FAILED_START = True
    SUPPORTS_LATE_EVENT = True
    LATE_EVENT_IS_REPORTED = True
    REQUIRE_STOPPED = True
    REQUIRE_PAUSED = True
    CHECK_FAILED_START_ORDER = True
    CHECK_RESUME_NO_TRACK_START = True
    CHECK_STOP_WHILE_PAUSED = True
    CHECK_FAILED_START_WHILE_PLAYING = True
    CHECK_REPLAY = True
    CHECK_STOP_BEFORE_START = True
    # SUPPORTS_TRACK_ERROR keeps its default, True.

    def setUp(self):
        self.player = FakePlayer()
        self.addCleanup(self.assert_no_job_failed)
        # closes after the backend shutdown, which posts a stop
        self.addCleanup(self.player.thread.close)
        super().setUp()
        # a failed test leaves no hold when the backend shuts down
        self.addCleanup(self.player.thread.release)

    def assert_no_job_failed(self):
        self.assertEqual(self.player.thread.errors, [])

    def make_backend(self):
        return CallbackBackend(self.player)

    def finish_track(self):
        self.player.finish()

    def fail_track(self):
        self.player.finish("decode error")

    def fail_next_start(self):
        self.player.fail_next = True

    def late_event_from(self, uri):
        self.player.late_end(uri)

    def hold_next_start(self):
        self.player.thread.hold()

    def release_start(self):
        self.player.thread.release()

    def settle(self):
        self.player.thread.drain()
```

## Rules for a driver

- Register `end_all()` after `super().setUp()`. The harness registers the shutdown of the backend in `setUp()`, and cleanups run in reverse order. `end_all()` then ends each process before the shutdown.
- Register `close()` before `super().setUp()` when the shutdown of the backend posts a job. A `post()` after `close()` raises `RuntimeError`, and the shutdown runs before a cleanup that was registered earlier. Register `release()` after `super().setUp()`, so that a failed test leaves no hold when the shutdown runs.
- Call `FakePopen.settle()` in `settle()`. It does not wait for the monitor of a running process, because that thread ends when the test ends the process. Do not join such a thread.
- A fake answers on another thread. A backend then sees the same order of calls and reports as with the real player.
- Do not set a timeout to decide a result. Wait for an `Event`, and fail with a message that names what did not happen.
- Read `PlayerThread.errors` at the end of a test, and fail the test when it is not empty.

---
[← Prev](media-backend-conformance.md) · [Home](index.md) · [Next →](ocp.md)
