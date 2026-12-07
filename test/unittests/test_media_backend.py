"""Mutation proof for ovoscope.media_backend.

A conforming fake backend passes every contract test. Each broken variant
breaks one rule, and only the tests for that rule fail.
"""
import io
import re
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import pytest

try:
    from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent
except ImportError:
    pytest.skip("ovoscope.media_backend needs ovos-plugin-manager>=3.2.4a2",
                allow_module_level=True)

from ovoscope import media_backend
from ovoscope.media_fakes import PlayerThread


class FakeBackend(AudioPlayerBackend):
    """Conforming backend. The ``on_*`` methods are the fake player's callbacks."""

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.uri = None
        self.playing = False
        self.fail_next = False
        self.hold = False
        self.held = False

    def supported_uris(self):
        return ["file"]

    def load_track(self, uri, metadata=None):
        self.uri = uri
        return True

    def play(self):
        if self.fail_next:
            self.fail_next = False
            self.start_failed()
            return
        if self.hold:
            self.held = True
            return
        self.playing = True
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)

    def release_start(self):
        self.hold = False
        if self.held:
            self.held = False
            self.play()

    def start_failed(self):
        self.report_track_end(uri=self.uri, error="no such file")

    def _stop(self):
        if self.held:
            self.held = False
            self.report(PlaybackEvent.STOPPED, uri=self.uri)
            return True
        if not self.playing:
            return False
        self.playing = False
        self.report_track_end(uri=self.uri)
        return True

    def pause(self):
        self.report(PlaybackEvent.PAUSED, uri=self.uri)

    def resume(self):
        self.report(PlaybackEvent.RESUMED, uri=self.uri)

    def on_eof(self):
        self.playing = False
        self.report_track_end(uri=self.uri)

    def on_decode_error(self):
        self.playing = False
        self.report_track_end(uri=self.uri, error="decode error")

    def on_player_end(self, uri):
        self.report_track_end(uri=uri)


class EndOfMediaWithoutUri(FakeBackend):
    def on_eof(self):
        self.playing = False
        self.report(PlaybackEvent.END_OF_MEDIA)


class ErrorWithoutUri(FakeBackend):
    def on_decode_error(self):
        self.playing = False
        self.report(PlaybackEvent.ERROR, error="decode error")


class StopReportsEndOfMedia(FakeBackend):
    def _stop(self):
        if not self.playing:
            return False
        self.playing = False
        self.report(PlaybackEvent.END_OF_MEDIA, uri=self.uri)
        return True


class StartAfterSwitchStop(FakeBackend):
    """The stop() of a switched track reports TRACK_START first, which
    clears the stop flag, so the end is END_OF_MEDIA."""

    switching = False

    def play(self):
        self.switching = self.playing
        super().play()

    def _stop(self):
        if self.switching:
            self.switching = False
            self.report(PlaybackEvent.TRACK_START, uri=self.uri)
        return super()._stop()


class StartAfterStopped(FakeBackend):
    """The stop() of a switched track reports STOPPED, then the TRACK_START
    of the next track, so no STOPPED follows the TRACK_START."""

    switching = False

    def play(self):
        self.switching = self.playing
        super().play()

    def _stop(self):
        stopped = super()._stop()
        if self.switching:
            self.switching = False
            self.report(PlaybackEvent.TRACK_START, uri=self.uri)
        return stopped


class SerializedStart(FakeBackend):
    """Conforming: a switched track starts on a worker thread that waits for
    ``go``. ``_stop`` lets the start finish, then reports STOPPED itself. The
    template does not forward the TRACK_START of the stopped play."""

    worker = None

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.go = threading.Event()

    def play(self):
        if not self.playing or self.fail_next:
            return super().play()
        self.go.clear()
        self.worker = threading.Thread(target=self._start_up)
        self.worker.start()

    def _start_up(self):
        self.go.wait()
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)

    def release(self):
        self.go.set()
        if self.worker is not None:
            self.worker.join()
            self.worker = None

    def _stop(self):
        if self.held:
            return super()._stop()
        self.release()
        if not self.playing:
            return False
        self.playing = False
        self.report(PlaybackEvent.STOPPED, uri=self.uri)
        return True


class LateConfirmOnPlayerThread(FakeBackend):
    """The player confirms a start after ``stop()``, on its own thread. That
    thread runs when ``settle()`` drains it, so the template starts its
    helper thread during ``settle()``. The second ``_stop``, on the helper,
    waits for ``gate``."""

    late_end = None  # the end event that the second _stop reports

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.player = PlayerThread()
        self.gate = threading.Event()
        self.unconfirmed = False
        self.start_pending = False
        self.late = False

    def play(self):
        if not self.playing:
            return super().play()
        self.unconfirmed = True

    def release_start(self):
        if self.start_pending:
            self.hold = False
            self.start_pending = False
            return self._confirm_later()
        super().release_start()

    def _confirm_later(self):
        self.player.hold()
        self.player.post(self._confirm)

    def _confirm(self):
        self.playing = True
        self.late = True
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)

    def _stop(self):
        if self.late:
            self.late = False
            self.gate.wait(5)
            if self.late_end is None:
                return super()._stop()
            self.playing = False
            self.report(self.late_end, uri=self.uri)
            return True
        switching = self.unconfirmed
        self.unconfirmed = False
        self.start_pending = self.held
        stopped = super()._stop()
        if switching:
            self._confirm_later()
        return stopped

    def shutdown(self):
        self.gate.set()
        super().shutdown()
        self.player.close()


class LateConfirmEndsAsNaturalEnd(LateConfirmOnPlayerThread):
    late_end = PlaybackEvent.END_OF_MEDIA


class LateConfirmEndsAsError(LateConfirmOnPlayerThread):
    late_end = PlaybackEvent.ERROR


class LateStartIsForwarded(LateConfirmOnPlayerThread):
    """A template that forwards the late TRACK_START and stops it again."""

    def bind_event_reporter(self, reporter):
        super().bind_event_reporter(reporter)
        self.reporter = reporter

    def _confirm(self):
        self.reporter(PlaybackEvent.TRACK_START, uri=self.uri)
        super()._confirm()


def drain_and_open_gate(self):
    self.backend.player.drain()
    self.backend.gate.set()


def drain_only(self):
    self.backend.player.drain()


class ErrorNotString(FakeBackend):
    def on_decode_error(self):
        self.playing = False
        self.report(PlaybackEvent.ERROR, error=RuntimeError("decode"), uri=self.uri)


class ResumedBeforePaused(FakeBackend):
    def pause(self):
        self.report(PlaybackEvent.RESUMED, uri=self.uri)

    def resume(self):
        self.report(PlaybackEvent.PAUSED, uri=self.uri)


class LoadFalseReportsError(FakeBackend):
    def load_track(self, uri, metadata=None):
        if self.fail_next:
            self.fail_next = False
            self.report(PlaybackEvent.ERROR, error="no such file", uri=uri)
            return False
        return super().load_track(uri, metadata)


class FailedStartWithoutUri(FakeBackend):
    def start_failed(self):
        self.report(PlaybackEvent.ERROR, error="no such file")


class TrackStartBeforeError(FakeBackend):
    def start_failed(self):
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)
        self.report_track_end(uri=self.uri, error="no such file")


class ResumeReportsTrackStart(FakeBackend):
    def resume(self):
        self.report(PlaybackEvent.RESUMED, uri=self.uri)
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)


class SwitchEndsWithNewUri(FakeBackend):
    def load_track(self, uri, metadata=None):
        was_playing, self.uri = self.playing, uri
        if was_playing:
            self.report(PlaybackEvent.END_OF_MEDIA, uri=uri)
        return True


class LateEventWithCurrentUri(FakeBackend):
    def on_player_end(self, uri):
        self.report_track_end(uri=self.uri)


class StopSwitchReportsEnd(FakeBackend):
    """A stop() during a switch reports the end of a track. Conforming when
    the uri is the replaced track's."""

    switched = False
    previous = None
    end_uri = "previous"

    def load_track(self, uri, metadata=None):
        self.switched = self.playing
        self.previous, self.uri = self.uri, uri
        return True

    def _stop(self):
        if self.switched:
            self.report(PlaybackEvent.END_OF_MEDIA,
                        uri=self.previous if self.end_uri == "previous" else self.uri)
        return super()._stop()


class StopSwitchReportsEndOfFirst(StopSwitchReportsEnd):
    pass


class StopSwitchReportsEndOfSecond(StopSwitchReportsEnd):
    end_uri = "current"


class StopSwitchEndsBothTracks(FakeBackend):
    """The host loads b while a plays and calls stop(). The player drops the
    load of b, and on its own thread reports the end of a, then the end of b
    with no TRACK_START of b."""

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.player = PlayerThread()
        self.previous = None
        self.start_pending = False

    def load_track(self, uri, metadata=None):
        self.previous = self.uri if self.playing else None
        return super().load_track(uri, metadata)

    def play(self):
        if self.previous is None:
            return super().play()
        self.start_pending = True

    def _stop(self):
        if not self.start_pending:
            return super()._stop()
        self.start_pending = False
        self.playing = False
        first, second = self.previous, self.uri
        self.player.post(lambda: self.report_track_end(uri=first))
        self.player.post(lambda: self.report_track_end(uri=second))
        return True

    def shutdown(self):
        super().shutdown()
        self.player.close()


class SilentStop(FakeBackend):
    def _stop(self):
        if self.held:
            self.held = False
            return True
        was_playing, self.playing = self.playing, False
        return was_playing


class PauseReportsResumed(FakeBackend):
    def pause(self):
        self.report(PlaybackEvent.RESUMED, uri=self.uri)

    def resume(self):
        pass


class DroppedLateEvent(FakeBackend):
    def on_player_end(self, uri):
        pass


class StopWhilePausedDoesNothing(FakeBackend):
    paused = False

    def pause(self):
        self.paused = True
        super().pause()

    def resume(self):
        self.paused = False
        super().resume()

    def _stop(self):
        return False if self.paused else super()._stop()


class FailedStartNamesPlayingTrack(FakeBackend):
    previous = None

    def load_track(self, uri, metadata=None):
        self.previous = self.uri
        return super().load_track(uri, metadata)

    def start_failed(self):
        self.report_track_end(uri=self.previous or self.uri,
                              error="no such file")


class ReplayReportsOneEnd(FakeBackend):
    ended = None

    def on_eof(self):
        self.playing = False
        if self.ended != self.uri:
            self.ended = self.uri
            self.report_track_end(uri=self.uri)


class StopBeforeStartLeaks(FakeBackend):
    """The stop() of a held start sets a flag of the backend that the
    TRACK_START does not clear, so the end of the next track is STOPPED."""

    leaked = False

    def _stop(self):
        if self.held:
            self.leaked = True
            self.held = False
            self.report(PlaybackEvent.STOPPED, uri=self.uri)
            return True
        return super()._stop()

    def on_eof(self):
        self.playing = False
        if self.leaked:
            self.leaked = False
            self.report(PlaybackEvent.STOPPED, uri=self.uri)
        else:
            self.report_track_end(uri=self.uri)


class UrilessEndBeforeEnd(FakeBackend):
    """A report with no uri that no check waits for."""

    def on_eof(self):
        self.report(PlaybackEvent.END_OF_MEDIA)
        super().on_eof()


class StopReportsUrilessEnd(FakeBackend):
    """Not at shutdown, which stops the backend in every test."""

    shut = False

    def shutdown(self):
        self.shut = True
        super().shutdown()

    def _stop(self):
        if not self.shut:
            self.report(PlaybackEvent.END_OF_MEDIA)
        return super()._stop()


class PauseReportsUrilessError(FakeBackend):
    def pause(self):
        self.report(PlaybackEvent.ERROR, error="pause failed")
        super().pause()


class SilentFalseStop(FakeBackend):
    """stop() stops the player, reports nothing and returns False."""

    def _stop(self):
        self.held = self.playing = False
        return False


class EndAlsoReportsStopped(FakeBackend):
    def on_eof(self):
        super().on_eof()
        self.report(PlaybackEvent.STOPPED, uri=self.uri)


class StopWhilePausedAlsoEnds(StopWhilePausedDoesNothing):
    def _stop(self):
        if self.paused:
            self.report(PlaybackEvent.END_OF_MEDIA, uri=self.uri)
            self.paused = False
        return FakeBackend._stop(self)


class StopBeforeStartKeepsUri(FakeBackend):
    """The end of the track after a stopped start names the stopped track."""

    stale = None

    def _stop(self):
        if self.held:
            self.stale = self.uri
        return super()._stop()

    def on_eof(self):
        self.playing = False
        self.report_track_end(uri=self.stale or self.uri)


class FailedStartReportsStrayError(FakeBackend):
    def start_failed(self):
        super().start_failed()
        self.report(PlaybackEvent.ERROR, error="stray", uri="file:///other.wav")


class StopWaitsForStart(FakeBackend):
    """stop() of a held start blocks until the start is released."""

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.released = threading.Event()

    def release_start(self):
        self.released.set()
        super().release_start()

    def _stop(self):
        if self.held:
            self.released.wait()
        return super()._stop()


class StopRaisesWhileHeld(FakeBackend):
    def _stop(self):
        if self.held:
            raise RuntimeError("boom")
        return super()._stop()


class UrilessEndInShutdown(FakeBackend):
    """Reports an END_OF_MEDIA with no uri only inside shutdown()."""

    def shutdown(self):
        self.report(PlaybackEvent.END_OF_MEDIA)
        super().shutdown()


class UrilessNonEndEvents(FakeBackend):
    """TRACK_START, STOPPED, PAUSED and RESUMED carry no uri."""

    def play(self):
        if self.fail_next or self.hold:
            return super().play()
        self.playing = True
        self.report(PlaybackEvent.TRACK_START)

    def _stop(self):
        if self.held or self.playing:
            self.held = self.playing = False
            self.report(PlaybackEvent.STOPPED)
            return True
        return False

    def pause(self):
        self.report(PlaybackEvent.PAUSED)

    def resume(self):
        self.report(PlaybackEvent.RESUMED)


class UrilessErrorFromAnotherThread(FakeBackend):
    """The fake player reports the ERROR from its own thread, when the test
    waits for it."""

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.test_waits = threading.Event()

    def on_decode_error(self):
        self.playing = False

        def report():
            self.test_waits.wait(5)
            self.report(PlaybackEvent.ERROR, error="decode error")

        threading.Thread(target=report, daemon=True).start()


def conformance_case(backend_cls, **capabilities):
    attrs = dict(SUPPORTS_PAUSE=True, SUPPORTS_FAILED_START=True,
                 SUPPORTS_LATE_EVENT=True, CHECK_FAILED_START_ORDER=True,
                 CHECK_RESUME_NO_TRACK_START=True, LATE_EVENT_IS_REPORTED=True,
                 REQUIRE_STOPPED=True, REQUIRE_PAUSED=True,
                 CHECK_STOP_WHILE_PAUSED=True,
                 CHECK_FAILED_START_WHILE_PLAYING=True, CHECK_REPLAY=True,
                 CHECK_STOP_BEFORE_START=True, event_timeout=0.3)
    attrs.update(capabilities)

    class Case(media_backend.MediaBackendConformanceHarness):
        def make_backend(self):
            return backend_cls()

        def finish_track(self):
            self.backend.on_eof()

        def fail_track(self):
            self.backend.on_decode_error()

        def fail_next_start(self):
            self.backend.fail_next = True

        def late_event_from(self, uri):
            self.backend.on_player_end(uri)

        def hold_next_start(self):
            self.backend.hold = True

        def release_start(self):
            self.backend.release_start()

        def wait_event(self, event, mark):
            if isinstance(self.backend, SerializedStart):
                self.backend.release()
            return super().wait_event(event, mark)

    for name, value in attrs.items():
        setattr(Case, name, value)
    Case.__name__ = Case.__qualname__ = f"{backend_cls.__name__}Case"
    return Case


def run_case(case):
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    return _run(suite)


def run_case_tests(case, names):
    return _run(unittest.TestSuite([case(name) for name in names]))


def _run(suite):
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    failed = {t.id().rsplit(".", 1)[-1] for t, _ in result.failures + result.errors}
    skipped = {t.id().rsplit(".", 1)[-1]: reason for t, reason in result.skipped}
    return result, failed, skipped


ALL_TESTS = {
    "test_end_of_media_carries_uri",
    "test_error_carries_uri",
    "test_stop_reports_only_stopped",
    "test_stop_during_track_switch_reports_only_stopped",
    "test_stop_before_track_start_reports_only_stopped",
    "test_stop_while_paused_reports_only_stopped",
    "test_failed_start_error_carries_uri",
    "test_failed_start_reports_no_track_start",
    "test_failed_start_while_playing_names_new_track",
    "test_pause_resume_order",
    "test_pause_resume_reports_no_track_start",
    "test_switch_end_events_name_first_track",
    "test_late_event_carries_earlier_uri",
    "test_replay_reports_each_end",
}

# The checks that run and pass for a driver with only the three required
# hooks and no flag.
DEFAULT_PASSED = {
    "test_end_of_media_carries_uri",
    "test_error_carries_uri",
    "test_stop_reports_only_stopped",
    "test_stop_during_track_switch_reports_only_stopped",
    "test_pause_resume_order",
    "test_switch_end_events_name_first_track",
}

STOP = "test_stop_reports_only_stopped"
SWITCH_STOP = "test_stop_during_track_switch_reports_only_stopped"
BEFORE_START = "test_stop_before_track_start_reports_only_stopped"
WHILE_PAUSED = "test_stop_while_paused_reports_only_stopped"
FAILED_PLAYING = "test_failed_start_while_playing_names_new_track"
REPLAY = "test_replay_reports_each_end"

MUTATIONS = {
    EndOfMediaWithoutUri: {"test_end_of_media_carries_uri", REPLAY, BEFORE_START},
    ErrorWithoutUri: {"test_error_carries_uri"},
    StopReportsEndOfMedia: {STOP, SWITCH_STOP, WHILE_PAUSED, BEFORE_START},
    StartAfterSwitchStop: {SWITCH_STOP},
    StartAfterStopped: {SWITCH_STOP},
    FailedStartWithoutUri: {"test_failed_start_error_carries_uri",
                            "test_failed_start_reports_no_track_start",
                            FAILED_PLAYING},
    TrackStartBeforeError: {"test_failed_start_reports_no_track_start",
                            FAILED_PLAYING},
    ResumeReportsTrackStart: {"test_pause_resume_reports_no_track_start"},
    SwitchEndsWithNewUri: {"test_switch_end_events_name_first_track",
                           FAILED_PLAYING},
    LateEventWithCurrentUri: {"test_late_event_carries_earlier_uri"},
    ErrorNotString: {"test_error_carries_uri"},
    ResumedBeforePaused: {"test_pause_resume_order"},
    LoadFalseReportsError: {"test_failed_start_error_carries_uri",
                            FAILED_PLAYING},
    StopSwitchReportsEndOfFirst: set(),
    StopSwitchReportsEndOfSecond: {SWITCH_STOP},
    StopWhilePausedDoesNothing: {WHILE_PAUSED},
    FailedStartNamesPlayingTrack: {FAILED_PLAYING},
    ReplayReportsOneEnd: {REPLAY},
    StopBeforeStartLeaks: {BEFORE_START},
    UrilessEndBeforeEnd: {"test_end_of_media_carries_uri", REPLAY, BEFORE_START},
    StopReportsUrilessEnd: {STOP, SWITCH_STOP, WHILE_PAUSED, BEFORE_START},
    PauseReportsUrilessError: {"test_pause_resume_order",
                               "test_pause_resume_reports_no_track_start",
                               WHILE_PAUSED},
    SilentFalseStop: {WHILE_PAUSED},
    EndAlsoReportsStopped: {REPLAY},
    StopWhilePausedAlsoEnds: {WHILE_PAUSED},
    StopBeforeStartKeepsUri: {BEFORE_START},
    FailedStartReportsStrayError: {FAILED_PLAYING},
}

# Caught only when the flag is on: the failing checks with the flag on.
FLAG_MUTATIONS = {
    SilentStop: ("REQUIRE_STOPPED", {STOP, SWITCH_STOP, WHILE_PAUSED, BEFORE_START}),
    PauseReportsResumed: ("REQUIRE_PAUSED", {"test_pause_resume_order"}),
    DroppedLateEvent: ("LATE_EVENT_IS_REPORTED",
                       {"test_late_event_carries_earlier_uri"}),
}


class TestMediaBackendConformance(unittest.TestCase):

    def test_conforming_backends_pass_every_test(self):
        for backend_cls in (FakeBackend, SerializedStart):
            with self.subTest(backend_cls.__name__):
                result, failed, skipped = run_case(conformance_case(backend_cls))
                self.assertEqual(failed, set())
                self.assertEqual(skipped, {})
                self.assertEqual(result.testsRun, len(ALL_TESTS))

    def test_flag_mutants_fail_only_with_their_flag(self):
        for backend_cls, (flag, expected) in FLAG_MUTATIONS.items():
            for value in (True, False):
                with self.subTest(backend_cls.__name__, **{flag: value}):
                    _, failed, skipped = run_case(
                        conformance_case(backend_cls, **{flag: value}))
                    self.assertEqual(failed, expected if value else set())
                    self.assertEqual(skipped, {})

    def test_uriless_error_fails_at_once(self):
        case = conformance_case(ErrorWithoutUri, event_timeout=5.0)
        start = time.monotonic()
        result, failed, _ = run_case_tests(case, ["test_error_carries_uri"])
        self.assertLess(time.monotonic() - start, 1.0)
        self.assertEqual(failed, {"test_error_carries_uri"})
        self.assertIn("ErrorWithoutUri reported ERROR without a uri; "
                      "the template dropped it", result.failures[0][1])

    def test_uriless_end_fails_the_test_that_no_wait_covers(self):
        result, failed, _ = run_case_tests(conformance_case(StopReportsUrilessEnd),
                                           [STOP])
        self.assertEqual(failed, {STOP})
        self.assertIn("StopReportsUrilessEnd reported an end event without a "
                      "uri; the template dropped it", result.failures[0][1])

    def test_track_start_of_failed_start_needs_the_order_flag(self):
        for order, expected in ((True, {FAILED_PLAYING}), (False, set())):
            with self.subTest(CHECK_FAILED_START_ORDER=order):
                _, failed, _ = run_case_tests(
                    conformance_case(TrackStartBeforeError,
                                     CHECK_FAILED_START_ORDER=order),
                    [FAILED_PLAYING])
                self.assertEqual(failed, expected)

    def test_stop_that_waits_for_held_start_fails_and_returns(self):
        case = conformance_case(StopWaitsForStart)
        test = case(BEFORE_START)
        results = []
        # on a thread: a harness that waits for stop() must not hang this run
        runner = threading.Thread(daemon=True, target=lambda: results.append(
            unittest.TextTestRunner(stream=io.StringIO()).run(test)))
        runner.start()
        runner.join(5)
        self.assertTrue(results, "the check did not return")
        self.assertIn("stop() did not return within 0.3s while the fake "
                      "player held the start", results[0].failures[0][1])
        self.assertFalse(test.backend.held)

    def test_stop_that_raises_while_start_is_held_fails_with_its_exception(self):
        test = conformance_case(StopRaisesWhileHeld)(BEFORE_START)
        with mock.patch("threading.excepthook") as excepthook:
            result = unittest.TextTestRunner(stream=io.StringIO()).run(test)
        self.assertEqual(len(result.failures + result.errors), 1)
        self.assertFalse(test.backend.held, "the start was not released")
        message = (result.failures + result.errors)[0][1]
        self.assertIn("RuntimeError: boom", message)
        self.assertNotIn("did not return", message)
        excepthook.assert_not_called()

    def test_uriless_end_in_shutdown_fails_every_check(self):
        """The whole-test uri check runs after the backend shutdown."""
        _, failed, skipped = run_case(conformance_case(UrilessEndInShutdown))
        self.assertEqual(failed, ALL_TESTS)
        self.assertEqual(skipped, {})

    def test_uri_is_required_only_on_end_events(self):
        _, failed, skipped = run_case(conformance_case(UrilessNonEndEvents))
        self.assertEqual(failed, set())
        self.assertEqual(skipped, {})

    def test_uriless_error_from_another_thread_wakes_the_waiter(self):
        """The raw and the filtered recorder share one Condition, so the
        report that the template drops wakes wait_event()."""
        case = conformance_case(UrilessErrorFromAnotherThread,
                                event_timeout=5.0)
        wait_event = case.wait_event

        def release_reporter_then_wait(self, event, mark):
            if event is PlaybackEvent.ERROR:
                self.backend.test_waits.set()
            return wait_event(self, event, mark)

        case.wait_event = release_reporter_then_wait
        start = time.monotonic()
        result, failed, _ = run_case_tests(case, ["test_error_carries_uri"])
        self.assertLess(time.monotonic() - start, 1.0)
        self.assertEqual(failed, {"test_error_carries_uri"})
        self.assertIn("UrilessErrorFromAnotherThread reported ERROR without a "
                      "uri; the template dropped it", result.failures[0][1])

    def test_stop_during_switch_allows_end_of_first_track_only(self):
        for backend_cls, passes in ((StopSwitchReportsEndOfFirst, True),
                                    (StopSwitchReportsEndOfSecond, False)):
            with self.subTest(backend_cls.__name__):
                _, failed, _ = run_case_tests(conformance_case(backend_cls),
                                              [SWITCH_STOP])
                self.assertEqual(failed, set() if passes else {SWITCH_STOP})

    def test_stop_during_switch_may_end_both_tracks(self):
        case = conformance_case(StopSwitchEndsBothTracks,
                                settle=lambda self: self.backend.player.drain())
        result, failed, _ = run_case_tests(case, [SWITCH_STOP])
        self.assertEqual(failed, set(), result.failures + result.errors)
        self.assertEqual(result.testsRun, 1)

    def test_abstract_intermediate_base_is_not_collected(self):
        class Intermediate(media_backend.MediaBackendConformanceHarness):
            pass

        class Concrete(Intermediate):
            def make_backend(self):
                return FakeBackend()

        self.assertFalse(Intermediate.__test__)
        self.assertTrue(Concrete.__test__)

    def test_driver_with_three_hooks_runs_the_default_checks(self):
        class Minimal(media_backend.MediaBackendConformanceHarness):
            def make_backend(self):
                return FakeBackend()

            def finish_track(self):
                self.backend.on_eof()

            def fail_track(self):
                self.backend.on_decode_error()

        result, failed, skipped = run_case(Minimal)
        self.assertEqual(failed, set())
        self.assertEqual(set(skipped), ALL_TESTS - DEFAULT_PASSED)
        self.assertEqual(result.testsRun - len(skipped), len(DEFAULT_PASSED))

    def test_track_error_support_can_be_declined(self):
        _, failed, skipped = run_case(
            conformance_case(FakeBackend, SUPPORTS_TRACK_ERROR=False))
        self.assertEqual(failed, set())
        self.assertEqual(skipped, {"test_error_carries_uri":
            "FakeBackendCase does not declare SUPPORTS_TRACK_ERROR"})

    def test_wait_ready_runs_after_track_start(self):
        calls = []
        case = conformance_case(FakeBackend)
        case.wait_ready = lambda self: calls.append(
            [e.name for e, _ in self.recorder.events])
        run_case_tests(case, ["test_end_of_media_carries_uri"])
        self.assertEqual(calls, [["TRACK_START"]])

    def test_serialized_start_after_stop_is_not_forwarded(self):
        case = conformance_case(SerializedStart)
        test = case("test_stop_during_track_switch_reports_only_stopped")
        result = unittest.TextTestRunner(stream=io.StringIO()).run(test)
        self.assertTrue(result.wasSuccessful())
        names = [e.name for e, _ in test.recorder.events]
        self.assertEqual(names, ["TRACK_START", "STOPPED"])

    def test_stop_checks_wait_for_a_helper_that_starts_during_settle(self):
        for check in (SWITCH_STOP, BEFORE_START):
            for backend_cls, expected in ((LateConfirmOnPlayerThread, set()),
                                          (LateConfirmEndsAsNaturalEnd, {check}),
                                          (LateConfirmEndsAsError, {check})):
                with self.subTest(f"{check} {backend_cls.__name__}"):
                    _, failed, skipped = run_case_tests(
                        conformance_case(backend_cls,
                                         settle=drain_and_open_gate), [check])
                    self.assertEqual(failed, expected)
                    self.assertEqual(skipped, {})

    def test_stop_checks_fail_when_the_late_start_is_forwarded(self):
        for check in (SWITCH_STOP, BEFORE_START):
            with self.subTest(check):
                case = conformance_case(LateStartIsForwarded,
                                        settle=drain_and_open_gate)
                test = case(check)
                result = unittest.TextTestRunner(stream=io.StringIO()).run(test)
                self.assertEqual(len(result.failures), 1)
                self.assertIn("after stop(): ", result.failures[0][1])
                names = [e.name for e, _ in test.recorder.events]
                late = len(names) - 1 - names[::-1].index("TRACK_START")
                self.assertIn("STOPPED", names[late:])

    def test_stop_check_fails_when_the_late_stop_does_not_end(self):
        for check in (SWITCH_STOP, BEFORE_START):
            with self.subTest(check):
                result, failed, _ = run_case_tests(
                    conformance_case(LateConfirmOnPlayerThread,
                                     settle=drain_only), [check])
                self.assertEqual(failed, {check})
                self.assertIn("the late stop of the template did not end "
                              "within 0.3s", result.failures[0][1])

    def test_stop_check_ignores_a_late_stop_thread_of_another_case(self):
        release = threading.Event()
        stray = threading.Thread(target=release.wait, daemon=True,
                                 name="MediaBackend-late-stop")
        stray.start()
        self.addCleanup(stray.join)
        self.addCleanup(release.set)
        stray.join = mock.Mock(wraps=stray.join)
        _, failed, _ = run_case_tests(conformance_case(FakeBackend),
                                      [SWITCH_STOP, BEFORE_START])
        self.assertEqual(failed, set())
        stray.join.assert_not_called()
        self.assertTrue(stray.is_alive())

    def test_pause_defaults_to_can_pause(self):
        class NoPause(FakeBackend):
            can_pause = False

        for backend_cls, expect_skip in ((FakeBackend, False), (NoPause, True)):
            with self.subTest(backend_cls.__name__):
                _, failed, skipped = run_case(
                    conformance_case(backend_cls, SUPPORTS_PAUSE=None))
                self.assertEqual(failed, set())
                self.assertEqual("test_pause_resume_order" in skipped, expect_skip)

    def test_each_mutation_fails_only_its_rule(self):
        for backend_cls, expected in MUTATIONS.items():
            with self.subTest(backend_cls.__name__):
                _, failed, skipped = run_case(conformance_case(backend_cls))
                self.assertEqual(failed, expected)
                self.assertEqual(skipped, {})

    def test_undeclared_capabilities_skip_with_reason(self):
        case = conformance_case(FakeBackend, SUPPORTS_PAUSE=False,
                                SUPPORTS_FAILED_START=False,
                                SUPPORTS_LATE_EVENT=False,
                                CHECK_FAILED_START_ORDER=False,
                                CHECK_RESUME_NO_TRACK_START=False,
                                LATE_EVENT_IS_REPORTED=False,
                                REQUIRE_STOPPED=False, REQUIRE_PAUSED=False,
                                CHECK_STOP_WHILE_PAUSED=False,
                                CHECK_FAILED_START_WHILE_PLAYING=False,
                                CHECK_REPLAY=False,
                                CHECK_STOP_BEFORE_START=False)
        _, failed, skipped = run_case(case)
        self.assertEqual(failed, set())
        self.assertEqual(skipped, {
            "test_failed_start_error_carries_uri":
                "FakeBackendCase does not declare SUPPORTS_FAILED_START",
            "test_failed_start_reports_no_track_start":
                "FakeBackendCase does not declare SUPPORTS_FAILED_START",
            "test_pause_resume_order":
                "FakeBackendCase does not declare SUPPORTS_PAUSE",
            "test_pause_resume_reports_no_track_start":
                "FakeBackendCase does not declare CHECK_RESUME_NO_TRACK_START",
            "test_late_event_carries_earlier_uri":
                "FakeBackendCase does not declare SUPPORTS_LATE_EVENT",
            "test_stop_while_paused_reports_only_stopped":
                "FakeBackendCase does not declare SUPPORTS_PAUSE",
            "test_failed_start_while_playing_names_new_track":
                "FakeBackendCase does not declare SUPPORTS_FAILED_START",
            "test_stop_before_track_start_reports_only_stopped":
                "FakeBackendCase does not declare CHECK_STOP_BEFORE_START",
            "test_replay_reports_each_end":
                "FakeBackendCase does not declare CHECK_REPLAY",
        })

    def test_missing_event_fails_with_recorded_events(self):
        class Silent(FakeBackend):
            def on_eof(self):
                self.report(PlaybackEvent.PAUSED, uri=self.uri)

        case = conformance_case(Silent)
        case.event_timeout = 0.05
        suite = unittest.TestSuite([case("test_end_of_media_carries_uri")])
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        message = result.failures[0][1]
        self.assertIn("no END_OF_MEDIA within 0.05s", message)
        self.assertIn("TRACK_START {'uri': 'file:///ovoscope/track_a.wav'}, PAUSED", message)

    def test_abstract_harness_skips(self):
        self.assertFalse(media_backend.MediaBackendConformanceHarness.__test__)
        self.assertTrue(conformance_case(FakeBackend).__test__)
        _, failed, skipped = run_case(media_backend.MediaBackendConformanceHarness)
        self.assertEqual(failed, set())
        self.assertEqual(set(skipped), ALL_TESTS)

    def test_docs_example_passes(self):
        page = Path(__file__).parents[2] / "docs" / "media-backend-conformance.md"
        code = re.search(r"```python\n(.*?)```", page.read_text(), re.S).group(1)
        namespace = {"__name__": "docs_example"}
        exec(code, namespace)
        result, failed, skipped = run_case(namespace["TestToyBackend"])
        self.assertEqual(failed, set())
        self.assertEqual(result.testsRun, len(ALL_TESTS))
        self.assertEqual(set(skipped), ALL_TESTS - DEFAULT_PASSED - {
            "test_late_event_carries_earlier_uri"})
