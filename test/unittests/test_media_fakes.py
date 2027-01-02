"""Tests of ovoscope.media_fakes: the fakes alone, and two toy backends that
pass MediaBackendConformanceHarness on them."""
import io
import re
import signal
import subprocess
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import pytest

try:
    from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent
except ImportError:
    pytest.skip("ovoscope.media_backend needs ovos-plugin-manager>=3.2.4a2",
                allow_module_level=True)

from ovoscope import media_fakes
from ovoscope.media_backend import MediaBackendConformanceHarness
from ovoscope.media_fakes import FakePopen, PlayerThread

BOUND = 5.0


class PlayerThreadTest(unittest.TestCase):

    def setUp(self):
        self.player = PlayerThread("test-player")
        self.addCleanup(self.player.close)

    def test_jobs_run_in_order_on_one_other_thread(self):
        ran = []
        for number in range(5):
            self.player.post(
                lambda n=number: ran.append((n, threading.current_thread())))
        self.player.drain()
        self.assertEqual([n for n, _ in ran], [0, 1, 2, 3, 4])
        threads = {thread for _, thread in ran}
        self.assertEqual(len(threads), 1)
        thread = threads.pop()
        self.assertIsNot(thread, threading.current_thread())
        self.assertEqual((thread.name, thread.daemon), ("test-player", True))

    def test_hold_stops_the_next_job_until_release(self):
        ran = []
        self.player.hold()
        self.player.post(lambda: ran.append("job"))
        self.assertTrue(self.player.at_hold.wait(BOUND))
        self.assertEqual(ran, [])
        self.player.release()
        self.assertFalse(self.player.at_hold.is_set())
        self.player.drain()
        self.assertEqual(ran, ["job"])

    def test_job_that_holds_stops_the_job_after_it(self):
        ran = []

        def first():
            ran.append("first")
            self.player.hold()

        self.player.post(first)
        self.player.post(lambda: ran.append("second"))
        self.assertTrue(self.player.at_hold.wait(BOUND))
        self.assertEqual(ran, ["first"])
        self.player.drain()
        self.assertEqual(ran, ["first", "second"])

    def test_drain_returns_after_every_job_ran(self):
        ran = []
        self.player.hold()
        for number in range(3):
            self.player.post(lambda n=number: ran.append(n))
        self.player.drain()
        self.assertEqual(ran, [0, 1, 2])

    @mock.patch.object(media_fakes, "TIMEOUT", 0.2)
    def test_drain_raises_when_a_job_blocks(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.player.post(lambda: gate.wait(BOUND))
        with self.assertRaises(AssertionError) as raised:
            self.player.drain()
        self.assertIn("1 posted jobs of test-player did not finish",
                      str(raised.exception))

    def test_drain_by_a_job_is_an_error_and_the_queue_goes_on(self):
        ran = []
        self.player.post(self.player.drain)
        self.player.post(lambda: ran.append("next"))
        self.player.drain()
        self.assertEqual(ran, ["next"])
        self.assertEqual([type(e) for e in self.player.errors], [AssertionError])
        self.assertIn("would wait for itself", str(self.player.errors[0]))

    def test_raising_job_lands_in_errors_and_the_next_job_runs(self):
        ran = []

        def broken():
            raise ValueError("broken job")

        self.player.post(broken)
        self.player.post(lambda: ran.append("next"))
        self.player.drain()
        self.assertEqual(ran, ["next"])
        self.assertEqual([str(e) for e in self.player.errors], ["broken job"])

    def test_close_releases_a_hold_and_ends_the_worker(self):
        ran = []
        self.player.hold()
        self.player.post(lambda: ran.append("job"))
        self.assertTrue(self.player.at_hold.wait(BOUND))
        self.player.close()
        self.assertEqual(ran, ["job"])
        self.assertNotIn("test-player", [t.name for t in threading.enumerate()])

    def test_release_then_hold_runs_one_job_and_holds_the_next(self):
        ran = []
        self.player.hold()
        self.player.post(lambda: ran.append(1))
        self.player.post(lambda: ran.append(2))
        self.assertTrue(self.player.at_hold.wait(BOUND))
        self.player.release()
        self.player.hold()
        self.assertTrue(self.player.at_hold.wait(BOUND))
        self.assertEqual(ran, [1])
        self.player.drain()
        self.assertEqual(ran, [1, 2])

    def test_close_by_a_job_is_an_error_and_the_queue_goes_on(self):
        ran = []
        self.player.post(self.player.close)
        self.player.post(lambda: ran.append("next"))
        self.player.drain()
        self.assertEqual(ran, ["next"])
        self.assertEqual([type(e) for e in self.player.errors], [AssertionError])
        self.assertIn("would join itself", str(self.player.errors[0]))

    def test_second_close_does_nothing(self):
        self.player.close()
        self.player.close()

    def test_post_after_close_raises(self):
        self.player.close()
        with self.assertRaises(RuntimeError):
            self.player.post(lambda: None)


class FakeProcessTest(unittest.TestCase):

    def setUp(self):
        self.popen = FakePopen()
        self.addCleanup(self.popen.end_all)

    def monitor(self, process, results):
        """A thread like the monitor of a plugin: it waits for the process."""
        thread = self.popen.thread(
            target=lambda: results.append(process.wait()))
        thread.start()
        return thread

    def test_poll_is_none_while_it_runs_and_the_code_after_exit(self):
        process = self.popen(["player", "a.wav"], stdout=None)
        self.assertEqual((process.poll(), process.running), (None, True))
        self.assertEqual((process.cmd, process.kwargs),
                         (["player", "a.wav"], {"stdout": None}))
        process.exit(3)
        self.assertEqual(process.wait(), 3)
        self.assertEqual((process.poll(), process.returncode, process.running),
                         (3, 3, False))
        self.assertTrue(process.commanded.is_set())

    def test_first_exit_wins(self):
        process = self.popen(["player"])
        process.exit(3)
        process.kill()
        self.assertEqual(process.wait(), 3)

    def test_terminate_and_kill_codes(self):
        terminated, killed = self.popen(["a"]), self.popen(["b"])
        terminated.terminate()
        killed.kill()
        self.assertEqual((terminated.wait(), killed.wait()), (-15, -9))
        self.assertNotEqual(terminated.pid, killed.pid)

    def test_signals_are_recorded(self):
        process = self.popen(["player"])
        process.send_signal(signal.SIGSTOP)
        self.assertEqual(process.signals, [signal.SIGSTOP])

    @mock.patch.object(media_fakes, "TIMEOUT", 0.2)
    def test_wait_on_the_test_thread_is_bounded(self):
        process = self.popen(["player"])
        with self.assertRaises(AssertionError) as raised:
            process.wait()
        self.assertIn(f"fake process {process.pid} did not exit",
                      str(raised.exception))

    def test_wait_with_a_timeout_raises_timeout_expired(self):
        process = self.popen(["player"])
        with self.assertRaises(subprocess.TimeoutExpired) as raised:
            process.wait(timeout=0.05)
        self.assertEqual((raised.exception.cmd, raised.exception.timeout),
                         (["player"], 0.05))

    def test_watcher_is_held_until_release(self):
        process = self.popen(["player"])
        process.hold_watcher()
        results = []
        thread = self.monitor(process, results)
        process.exit(0)
        self.assertTrue(process.at_hold.wait(BOUND))
        self.assertEqual(results, [])
        process.release_watcher()
        thread.join(BOUND)
        self.assertEqual(results, [0])

    def test_test_thread_is_never_held(self):
        process = self.popen(["player"])
        process.hold_watcher()
        process.exit(0)
        self.assertEqual((process.wait(), process.poll()), (0, 0))
        self.assertFalse(process.at_hold.is_set())

    def test_fail_next_raises_once(self):
        self.popen.fail_next = FileNotFoundError("player")
        with self.assertRaises(FileNotFoundError):
            self.popen(["player"])
        self.assertEqual((self.popen.fail_next, self.popen.processes), (None, []))
        process = self.popen(["player"])
        self.assertEqual(self.popen.processes, [process])

    def test_patch_gives_a_module_the_fakes(self):
        module = types.ModuleType("plugin")
        module.subprocess = subprocess
        module.threading = threading
        patcher = self.popen.patch(module)
        self.addCleanup(patcher.stop)
        self.assertIs(module.subprocess.Popen, self.popen)
        self.assertEqual(module.subprocess.DEVNULL, subprocess.DEVNULL)
        self.assertEqual(module.threading.Thread, self.popen.thread)
        self.assertIs(module.threading.Event, threading.Event)
        thread = module.threading.Thread(target=lambda: None)
        thread.start()
        self.assertEqual((self.popen.threads, thread.daemon), ([thread], True))
        self.assertIsNot(subprocess.Popen, self.popen)
        self.assertIsNot(threading.Thread, self.popen.thread)
        patcher.stop()
        self.assertIs(module.subprocess, subprocess)

    def test_end_all_ends_a_held_watcher_and_a_running_process(self):
        held, running = self.popen(["a"]), self.popen(["b"])
        results = []
        held.hold_watcher()
        threads = [self.monitor(held, results), self.monitor(running, results)]
        held.exit(0)
        self.assertTrue(held.at_hold.wait(BOUND))
        self.popen.end_all()
        self.assertEqual(sorted(results), [0, 0])
        self.assertEqual([t.is_alive() for t in threads], [False, False])
        self.assertEqual([p.worker.is_alive() for p in (held, running)],
                         [False, False])

    def start_call(self, results, cmd=("player",)):
        """A thread that calls Popen like the worker of a plugin."""
        def call():
            try:
                results.append(self.popen(list(cmd)))
            except Exception as error:
                results.append(error)

        thread = self.popen.thread(target=call)
        thread.start()
        return thread

    def test_process_made_after_end_all_exits_at_once(self):
        self.popen.end_all()
        late = self.popen(["late"])
        self.assertEqual((late.wait(), late.running), (0, False))

    def test_start_hold_keeps_the_process_until_release(self):
        self.popen.hold_next_start()
        results = []
        thread = self.start_call(results)
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        self.assertEqual((self.popen.processes, results), ([], []))
        self.popen.release_start()
        thread.join(BOUND)
        self.assertEqual(len(self.popen.processes), 1)
        self.assertEqual(results, self.popen.processes)

    def test_second_hold_after_a_release_holds_the_next_call_only(self):
        made = []
        self.popen.hold_next_start()
        first = self.popen.thread(
            target=lambda: made.append(self.popen(["first"]).cmd))
        first.start()
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        self.popen.release_start()
        self.popen.hold_next_start()
        first.join(BOUND)
        self.assertEqual((made, first.is_alive()), ([["first"]], False))
        second = self.popen.thread(
            target=lambda: made.append(self.popen(["second"]).cmd))
        second.start()
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        self.assertEqual(made, [["first"]])
        self.popen.release_start()
        second.join(BOUND)
        self.assertEqual(made, [["first"], ["second"]])

    def test_second_hold_after_a_release_keeps_the_second_thread_held(self):
        self.popen.hold_next_start()
        first = self.popen.thread(target=lambda: self.popen(["first"]))
        first.start()
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        self.popen.release_start()
        first.join(BOUND)
        self.popen.hold_next_start()
        second = self.popen.thread(target=lambda: self.popen(["second"]),
                                   name="second")
        second.start()
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        with mock.patch.object(media_fakes, "TIMEOUT", 0.2):
            with self.assertRaises(AssertionError) as raised:
                self.popen.settle()
        self.assertIn("second (held at the start)", str(raised.exception))
        self.popen.release_start()
        second.join(BOUND)

    def test_thread_is_a_daemon_also_when_the_plugin_says_no(self):
        thread = self.popen.thread(target=lambda: None, daemon=False)
        self.assertTrue(thread.daemon)

    def test_settle_waits_for_a_thread_that_polled_a_process_told_to_exit(self):
        process = self.popen(["player"])
        polled, again = [], threading.Event()

        def target():
            polled.append(process.poll())
            again.wait(BOUND)
            polled.append(process.poll())

        self.popen.thread(target=target).start()
        self.popen.settle()
        process.exit(0)
        with mock.patch.object(media_fakes, "TIMEOUT", 0.2):
            with self.assertRaises(AssertionError):
                self.popen.settle()
        again.set()
        self.popen.settle()
        self.assertEqual(polled, [None, 0])

    def test_settle_waits_for_a_thread_that_left_wait_by_timeout(self):
        process = self.popen(["player"])
        left, gate = threading.Event(), threading.Event()

        def target():
            try:
                process.wait(timeout=0.01)
            except subprocess.TimeoutExpired:
                left.set()
                gate.wait(BOUND)

        self.popen.thread(target=target).start()
        self.assertTrue(left.wait(BOUND))
        with mock.patch.object(media_fakes, "TIMEOUT", 0.2):
            with self.assertRaises(AssertionError):
                self.popen.settle()
        gate.set()
        self.popen.settle()

    def test_thread_that_polled_then_is_held_at_the_start_is_not_quiet(self):
        running = self.popen(["a"])
        self.popen.hold_next_start()

        def target():
            running.poll()
            self.popen(["b"])

        thread = self.popen.thread(target=target)
        thread.start()
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        with mock.patch.object(media_fakes, "TIMEOUT", 0.2):
            with self.assertRaises(AssertionError) as raised:
                self.popen.settle()
        self.assertIn(f"{thread.name} (held at the start)", str(raised.exception))

    def test_settle_is_woken_by_the_end_of_a_thread(self):
        """A lost wake-up costs TIMEOUT and fails nothing else, so this test
        reads the time."""
        gate = threading.Event()
        self.popen.thread(target=lambda: gate.wait(BOUND)).start()

        def open_gate():
            with self.popen._cond:
                gate.set()

        opener = threading.Thread(target=open_gate, daemon=True)
        start = time.monotonic()
        with self.popen._cond:
            opener.start()
            self.popen.settle()
        self.assertLess(time.monotonic() - start, BOUND / 2)

    def test_call_after_a_held_one_is_not_held(self):
        self.popen.hold_next_start()
        held, free = [], []
        first = self.start_call(held)
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        second = self.start_call(free, ("second",))
        second.join(BOUND)
        self.assertEqual([p.cmd for p in free], [["second"]])
        self.assertEqual(held, [])
        self.popen.release_start()
        first.join(BOUND)
        self.assertEqual([p.cmd for p in self.popen.processes],
                         [["second"], ["player"]])

    def test_held_call_raises_fail_next_once_after_release(self):
        self.popen.fail_next = FileNotFoundError("player")
        self.popen.hold_next_start()
        results = []
        thread = self.start_call(results)
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        self.assertIsNotNone(self.popen.fail_next)
        self.popen.release_start()
        thread.join(BOUND)
        self.assertEqual([type(r) for r in results], [FileNotFoundError])
        self.assertEqual((self.popen.fail_next, self.popen.processes), (None, []))
        self.assertEqual(len([self.popen(["again"])]), 1)

    def test_call_on_the_test_thread_with_an_armed_hold_raises(self):
        self.popen.hold_next_start()
        with self.assertRaises(AssertionError) as raised:
            self.popen(["player"])
        self.assertIn("on the test thread while a start hold is armed",
                      str(raised.exception))
        self.assertEqual(self.popen.processes, [])
        results = []
        thread = self.start_call(results)
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        self.popen.release_start()
        thread.join(BOUND)
        self.assertEqual(len(results), 1)

    def test_settle_ignores_the_monitor_of_a_running_process_and_a_failed_start(self):
        running = self.popen(["a"])
        monitor = self.monitor(running, [])
        self.popen.fail_next = FileNotFoundError("player")
        failed = []
        self.start_call(failed)
        self.popen.settle()
        self.assertEqual([type(e) for e in failed], [FileNotFoundError])
        self.assertTrue(monitor.is_alive())

    def test_settle_after_a_release_waits_for_the_released_thread(self):
        self.popen.hold_next_start()
        done = []

        def target():
            done.append(self.popen(["player"]).pid)

        thread = self.popen.thread(target=target)
        thread.start()
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        # the helper cannot take the lock before settle() waits for it
        releaser = threading.Thread(target=self.release_under_lock, daemon=True)
        with self.popen._cond:
            releaser.start()
            self.popen.settle()
        self.assertEqual(done, [self.popen.processes[0].pid])
        releaser.join(BOUND)

    def release_under_lock(self):
        with self.popen._cond:
            self.popen.release_start()

    def test_settle_ends_a_poll_style_monitor(self):
        process = self.popen(["player"])
        polled, again = [], threading.Event()

        def target():
            polled.append(process.poll())
            again.wait(BOUND)
            polled.append(process.poll())

        thread = self.popen.thread(target=target)
        thread.start()
        self.popen.settle()
        self.assertEqual((polled, thread.is_alive()), ([None], True))
        process.exit(0)
        process.wait()
        again.set()
        self.popen.settle()
        thread.join(BOUND)
        self.assertEqual((polled, thread.is_alive()), ([None, 0], False))

    def test_settle_names_a_thread_held_at_the_start(self):
        self.popen.hold_next_start()
        thread = self.start_call([])
        self.assertTrue(self.popen.at_start_hold.wait(BOUND))
        with mock.patch.object(media_fakes, "TIMEOUT", 0.2):
            with self.assertRaises(AssertionError) as raised:
                self.popen.settle()
        self.assertIn(f"{thread.name} (held at the start)", str(raised.exception))

    def test_settle_names_a_watcher_held_at_the_exit(self):
        process = self.popen(["a"])
        process.hold_watcher()
        thread = self.monitor(process, [])
        process.exit(0)
        self.assertTrue(process.at_hold.wait(BOUND))
        with mock.patch.object(media_fakes, "TIMEOUT", 0.2):
            with self.assertRaises(AssertionError) as raised:
                self.popen.settle()
        self.assertIn(f"{thread.name} (held at the exit of process {process.pid})",
                      str(raised.exception))

    def test_a_thread_that_never_started_is_not_recorded(self):
        self.popen.thread(target=lambda: None)
        self.popen.settle()
        self.assertEqual(self.popen.threads, [])

    def test_patch_by_name_for_a_module_that_imports_the_names(self):
        module = types.ModuleType("plugin")
        module.Popen = subprocess.Popen
        module.Thread = threading.Thread
        for name, fake in (("Popen", self.popen), ("Thread", self.popen.thread)):
            patcher = mock.patch.object(module, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        process = module.Popen(["player"])
        thread = module.Thread(target=lambda: None)
        thread.start()
        self.assertEqual((self.popen.processes, self.popen.threads),
                         ([process], [thread]))


class NoHangTest(unittest.TestCase):

    def test_a_failed_test_leaves_no_thread_behind(self):
        popen = FakePopen()
        process = popen(["player"])
        process.hold_watcher()
        monitor = popen.thread(target=process.wait)
        monitor.start()
        process.exit(0)
        self.assertTrue(process.at_hold.wait(BOUND))
        popen.hold_next_start()
        starter = popen.thread(target=lambda: popen(["held"]))
        starter.start()
        self.assertTrue(popen.at_start_hold.wait(BOUND))
        player = PlayerThread("no-hang-player")
        player.hold()
        player.post(lambda: None)
        self.assertTrue(player.at_hold.wait(BOUND))
        start = time.monotonic()
        popen.end_all()
        player.close()
        self.assertLess(time.monotonic() - start, BOUND)
        self.assertEqual([monitor.is_alive(), starter.is_alive(),
                          process.worker.is_alive(),
                          popen.processes[1].worker.is_alive()],
                         [False] * 4)
        self.assertNotIn("no-hang-player", [t.name for t in threading.enumerate()])


# Toy backends -----------------------------------------------------------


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


# Docs -------------------------------------------------------------------


def run_case(case):
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)


class TestDocs(unittest.TestCase):

    def test_docs_examples_run(self):
        page = Path(__file__).parents[2] / "docs" / "media-fakes.md"
        blocks = re.findall(r"```python\n(.*?)```", page.read_text(), re.S)
        self.assertEqual(len(blocks), 2)
        names = ("TestProcessBackend", "TestCallbackBackend")
        for number, (code, name) in enumerate(zip(blocks, names)):
            with self.subTest(name):
                module = types.ModuleType(f"docs_media_fakes_example_{number}")
                patcher = mock.patch.dict(sys.modules,
                                          {module.__name__: module})
                patcher.start()
                self.addCleanup(patcher.stop)
                exec(code, module.__dict__)
                result = run_case(getattr(module, name))
                self.assertEqual((result.failures, result.errors), ([], []))
                self.assertEqual(result.skipped, [])
                self.assertGreaterEqual(result.testsRun, 12)
