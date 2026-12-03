"""Mutation proof for ovoscope.media_backend.

A conforming fake backend passes every contract test. Each broken variant
breaks one rule, and only the tests for that rule fail.
"""
import io
import re
import threading
import unittest
from pathlib import Path

from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent

from ovoscope import media_backend




class FakeBackend(AudioPlayerBackend):
    """Conforming backend. The ``on_*`` methods are the fake player's callbacks."""

    def __init__(self, config=None, bus=None):
        super().__init__(config, bus)
        self.uri = None
        self.playing = False
        self.fail_next = False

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
        self.playing = True
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)

    def start_failed(self):
        self.report_track_end(uri=self.uri, error="no such file")

    def _stop(self):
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
    """A switched track starts on a worker thread, and a stop() during the
    start-up is lost: its TRACK_START clears the stop flag."""

    worker = None

    def play(self):
        if not self.playing:
            return super().play()
        self.stopped_in_startup = False
        self.worker = threading.Thread(target=self._start_up)
        self.started = threading.Event()
        self.worker.start()

    def _start_up(self):
        self.started.wait(0.02)
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)
        if self.stopped_in_startup:
            self.report_track_end(uri=self.uri)

    def _stop(self):
        if self.worker is not None and not self.started.is_set():
            self.stopped_in_startup = True
            self.started.set()
            return True
        return super()._stop()


class FailedStartWithoutUri(FakeBackend):
    def start_failed(self):
        self.report(PlaybackEvent.ERROR, error="no such file")


class TrackStartBeforeError(FakeBackend):
    def start_failed(self):
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)
        self.report_track_end(uri=self.uri, error="no such file")


class ResumeReportsTrackStart(FakeBackend):
    def resume(self):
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


def conformance_case(backend_cls, **capabilities):
    attrs = dict(supports_pause=True, supports_failed_start=True,
                 supports_late_event=True, check_failed_start_order=True)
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

        def settle(self):
            worker = getattr(self.backend, "worker", None)
            if worker is not None:
                self.backend.started.set()
                worker.join(self.event_timeout)

    for name, value in attrs.items():
        setattr(Case, name, value)
    Case.__name__ = Case.__qualname__ = f"{backend_cls.__name__}Case"
    return Case


def run_case(case):
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    failed = {t.id().rsplit(".", 1)[-1] for t, _ in result.failures + result.errors}
    skipped = {t.id().rsplit(".", 1)[-1]: reason for t, reason in result.skipped}
    return result, failed, skipped


ALL_TESTS = {
    "test_end_of_media_carries_uri",
    "test_error_carries_uri",
    "test_stop_reports_only_stopped",
    "test_stop_during_track_switch_reports_only_stopped",
    "test_failed_start_error_carries_uri",
    "test_failed_start_reports_no_track_start",
    "test_pause_resume_reports_no_track_start",
    "test_switch_end_events_name_first_track",
    "test_late_event_carries_earlier_uri",
}

MUTATIONS = {
    EndOfMediaWithoutUri: {"test_end_of_media_carries_uri"},
    ErrorWithoutUri: {"test_error_carries_uri"},
    StopReportsEndOfMedia: {"test_stop_reports_only_stopped",
                            "test_stop_during_track_switch_reports_only_stopped"},
    StartAfterSwitchStop: {"test_stop_during_track_switch_reports_only_stopped"},
    FailedStartWithoutUri: {"test_failed_start_error_carries_uri"},
    TrackStartBeforeError: {"test_failed_start_reports_no_track_start"},
    ResumeReportsTrackStart: {"test_pause_resume_reports_no_track_start"},
    SwitchEndsWithNewUri: {"test_switch_end_events_name_first_track"},
    LateEventWithCurrentUri: {"test_late_event_carries_earlier_uri"},
}


class TestMediaBackendConformance(unittest.TestCase):

    def test_conforming_backend_passes_every_test(self):
        result, failed, skipped = run_case(conformance_case(FakeBackend))
        self.assertEqual(failed, set())
        self.assertEqual(skipped, {})
        self.assertEqual(result.testsRun, len(ALL_TESTS))

    def test_each_mutation_fails_only_its_rule(self):
        for backend_cls, expected in MUTATIONS.items():
            with self.subTest(backend_cls.__name__):
                _, failed, skipped = run_case(conformance_case(backend_cls))
                self.assertEqual(failed, expected)
                self.assertEqual(skipped, {})

    def test_undeclared_capabilities_skip_with_reason(self):
        case = conformance_case(FakeBackend, supports_pause=False,
                                supports_failed_start=False,
                                supports_late_event=False,
                                check_failed_start_order=False)
        _, failed, skipped = run_case(case)
        self.assertEqual(failed, set())
        self.assertEqual(skipped, {
            "test_failed_start_error_carries_uri":
                "FakeBackendCase does not declare supports_failed_start",
            "test_failed_start_reports_no_track_start":
                "FakeBackendCase does not declare supports_failed_start",
            "test_pause_resume_reports_no_track_start":
                "FakeBackendCase does not declare supports_pause",
            "test_late_event_carries_earlier_uri":
                "FakeBackendCase does not declare supports_late_event",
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
        self.assertEqual(set(skipped), {"test_failed_start_error_carries_uri",
                                        "test_failed_start_reports_no_track_start"})
