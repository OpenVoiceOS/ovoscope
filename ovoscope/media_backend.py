"""Conformance tests for MediaBackend v2 plugins.

``MediaBackendConformanceHarness`` checks the events that a backend reports
through ``report(PlaybackEvent, **data)`` against the rules in
``ovos_plugin_manager.templates.media``. A plugin subclasses it and supplies a
driver for its own fake player.
"""
from __future__ import annotations

import threading
import unittest
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from ovos_plugin_manager.templates.media import PlaybackEvent

RecordedEvent = Tuple[PlaybackEvent, Dict[str, Any]]


class EventRecorder:
    """Reporter for ``bind_event_reporter`` that keeps every call in order."""

    def __init__(self):
        self.events: List[RecordedEvent] = []
        self._cond = threading.Condition()

    def __call__(self, event: PlaybackEvent, **data) -> None:
        with self._cond:
            self.events.append((event, data))
            self._cond.notify_all()

    def mark(self) -> int:
        """Index of the next event, to read the events of one step."""
        with self._cond:
            return len(self.events)

    def since(self, mark: int) -> List[RecordedEvent]:
        with self._cond:
            return list(self.events[mark:])

    def wait_for(self, event: PlaybackEvent, mark: int,
                 timeout: float) -> Optional[RecordedEvent]:
        """First ``event`` at or after ``mark``, or None after ``timeout``."""
        def find():
            for recorded in self.events[mark:]:
                if recorded[0] is event:
                    return recorded
            return None

        with self._cond:
            self._cond.wait_for(lambda: find() is not None, timeout)
            return find()


class MediaBackendConformanceHarness(unittest.TestCase):
    """Base class for the MediaBackend v2 event contract.

    Subclass it and implement the driver:

    - ``make_backend()``: a backend built on the plugin's fake player.
    - ``finish_track()``: the fake player ends the current track naturally.
    - ``fail_track()``: the fake player fails during the current track.

    Optional capabilities, each with a class attribute and a driver method:

    - ``SUPPORTS_PAUSE``: ``pause()`` and ``resume()`` work. ``None`` reads
      the backend's ``can_pause``.
    - ``SUPPORTS_FAILED_START`` with ``fail_next_start()``: the next
      ``load_track`` or ``play`` fails.
    - ``SUPPORTS_LATE_EVENT`` with ``late_event_from(uri)``: the fake player
      sends an end event for the earlier track ``uri``.
    - ``CHECK_FAILED_START_ORDER`` and ``CHECK_RESUME_NO_TRACK_START``: opt
      in to rules that the template does not state.

    ``settle()`` blocks until the fake player has no work left. Override it
    when the backend reports from a thread. The harness itself does not
    sleep: it waits for an expected event up to ``event_timeout`` seconds.
    """

    __test__ = False

    SUPPORTS_PAUSE: ClassVar[Optional[bool]] = None
    SUPPORTS_FAILED_START: ClassVar[bool] = False
    SUPPORTS_LATE_EVENT: ClassVar[bool] = False
    CHECK_FAILED_START_ORDER: ClassVar[bool] = False
    CHECK_RESUME_NO_TRACK_START: ClassVar[bool] = False
    event_timeout: ClassVar[float] = 5.0
    uri_a: ClassVar[str] = "file:///ovoscope/track_a.wav"
    uri_b: ClassVar[str] = "file:///ovoscope/track_b.wav"

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.__test__ = True

    # driver -------------------------------------------------------------

    def make_backend(self):
        raise NotImplementedError

    def finish_track(self) -> None:
        raise NotImplementedError

    def fail_track(self) -> None:
        raise NotImplementedError

    def fail_next_start(self) -> None:
        raise NotImplementedError

    def late_event_from(self, uri: str) -> None:
        raise NotImplementedError

    def settle(self) -> None:
        """Block until the backend has reported everything it will report."""

    # fixture ------------------------------------------------------------

    def setUp(self) -> None:
        if type(self) is MediaBackendConformanceHarness:
            self.skipTest("abstract harness: subclass it with a driver")
        self.recorder = EventRecorder()
        self.backend = self.make_backend()
        self.backend.bind_event_reporter(self.recorder)
        self.addCleanup(self.backend.shutdown)

    def _require(self, capability: str) -> None:
        value = getattr(self, capability)
        if capability == "SUPPORTS_PAUSE" and value is None:
            value = self.backend.can_pause
        if not value:
            self.skipTest(f"{type(self).__name__} does not declare {capability}")

    def _describe(self, events: List[RecordedEvent]) -> str:
        return "[" + ", ".join(f"{e.name} {d}" for e, d in events) + "]"

    def wait_event(self, event: PlaybackEvent, mark: int) -> Dict[str, Any]:
        """Data of the first ``event`` after ``mark``; fail on timeout."""
        found = self.recorder.wait_for(event, mark, self.event_timeout)
        if found is None:
            self.fail(f"no {event.name} within {self.event_timeout}s; "
                      f"recorded: {self._describe(self.recorder.since(0))}")
        return found[1]

    def start(self, uri: str) -> int:
        """Load and play ``uri``, wait for TRACK_START, return the mark."""
        mark = self.recorder.mark()
        self.assertTrue(self.backend.load_track(uri),
                        f"load_track({uri!r}) did not return True")
        self.backend.play()
        self.wait_event(PlaybackEvent.TRACK_START, mark)
        return mark

    # contract -----------------------------------------------------------

    def test_end_of_media_carries_uri(self):
        """report(): "Plugins SHOULD attach the uri ... END_OF_MEDIA"."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.finish_track()
        data = self.wait_event(PlaybackEvent.END_OF_MEDIA, mark)
        self.assertEqual(data.get("uri"), self.uri_a,
                         f"recorded: {self._describe(self.recorder.since(0))}")

    def test_error_carries_uri(self):
        """report(): "Plugins SHOULD attach the uri ... ERROR"."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.fail_track()
        data = self.wait_event(PlaybackEvent.ERROR, mark)
        self.assertEqual(data.get("uri"), self.uri_a,
                         f"recorded: {self._describe(self.recorder.since(0))}")
        self.assertIsInstance(data.get("error"), str,
                              "ERROR: the error kwarg is always a string")

    def test_stop_reports_only_stopped(self):
        """report_track_end(): "stop() was called ...: reports STOPPED"."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.backend.stop()
        self.settle()
        self._assert_only_stopped(self.recorder.since(mark))

    def test_stop_during_track_switch_reports_only_stopped(self):
        """report_track_end(): "stop() was called ...: reports STOPPED"."""
        self.start(self.uri_a)
        self.assertTrue(self.backend.load_track(self.uri_b))
        self.backend.play()
        mark = self.recorder.mark()
        self.backend.stop()
        self.settle()
        events = self.recorder.since(mark)
        rest = list(events)
        names = [e for e, _ in rest]
        # The start of the second track may still report: allowed when a
        # STOPPED follows it.
        while PlaybackEvent.TRACK_START in names:
            index = names.index(PlaybackEvent.TRACK_START)
            self.assertIn(PlaybackEvent.STOPPED, names[index:],
                          f"after stop(): {self._describe(events)}")
            del names[index], rest[index]
        self._assert_only_stopped(rest)

    def _assert_only_stopped(self, events: List[RecordedEvent]) -> None:
        others = [e for e, _ in events if e is not PlaybackEvent.STOPPED]
        self.assertEqual(others, [],
                         f"after stop(): {self._describe(events)}")

    def test_failed_start_error_carries_uri(self):
        """report(): "Plugins SHOULD attach the uri ... ERROR"."""
        self._require("SUPPORTS_FAILED_START")
        events, loaded = self._failed_start()
        if not loaded:
            self.assertEqual(events, [], "load_track: 'Reports nothing'")
            return
        errors = [d for e, d in events if e is PlaybackEvent.ERROR]
        self.assertTrue(errors, f"no ERROR: {self._describe(events)}")
        self.assertEqual(errors[0].get("uri"), self.uri_a,
                         self._describe(events))

    def test_failed_start_reports_no_track_start(self):
        """Opt-in: the template states no order for a failed start."""
        self._require("SUPPORTS_FAILED_START")
        self._require("CHECK_FAILED_START_ORDER")
        events, _ = self._failed_start()
        names = [e for e, _ in events]
        self.assertNotIn(PlaybackEvent.TRACK_START, names,
                         f"failed start: {self._describe(events)}")

    def _failed_start(self) -> Tuple[List[RecordedEvent], bool]:
        mark = self.recorder.mark()
        self.fail_next_start()
        if not self.backend.load_track(self.uri_a):
            self.settle()
            return self.recorder.since(mark), False
        self.backend.play()
        self.wait_event(PlaybackEvent.ERROR, mark)
        self.settle()
        return self.recorder.since(mark), True

    def test_pause_resume_order(self):
        """PlaybackEvent: PAUSED and RESUMED are "observation-only and optional"."""
        names = [e for e, _ in self._pause_resume()]
        if PlaybackEvent.PAUSED in names and PlaybackEvent.RESUMED in names:
            self.assertLess(names.index(PlaybackEvent.PAUSED),
                            names.index(PlaybackEvent.RESUMED),
                            self._describe(self.recorder.since(0)))

    def test_pause_resume_reports_no_track_start(self):
        """Opt-in: the template does not state this rule."""
        self._require("CHECK_RESUME_NO_TRACK_START")
        events = self._pause_resume()
        names = [e for e, _ in events]
        self.assertNotIn(PlaybackEvent.TRACK_START, names,
                         f"pause/resume: {self._describe(events)}")

    def _pause_resume(self) -> List[RecordedEvent]:
        self._require("SUPPORTS_PAUSE")
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.backend.pause()
        self.backend.resume()
        self.settle()
        return self.recorder.since(mark)

    def test_switch_end_events_name_first_track(self):
        """report(): the uri lets the daemon "drop a stale event"."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.start(self.uri_b)
        self.settle()
        events = self.recorder.since(mark)
        wrong = [(e, d) for e, d in events
                 if e in (PlaybackEvent.END_OF_MEDIA, PlaybackEvent.ERROR)
                 and d.get("uri") != self.uri_a]
        self.assertEqual(wrong, [], f"track switch: {self._describe(events)}")

    def test_late_event_carries_earlier_uri(self):
        """report(): "a late callback from a previous track" carries its uri."""
        self._require("SUPPORTS_LATE_EVENT")
        self.start(self.uri_a)
        self.start(self.uri_b)
        mark = self.recorder.mark()
        self.late_event_from(self.uri_a)
        self.settle()
        events = self.recorder.since(mark)
        ends = [d for e, d in events
                if e in (PlaybackEvent.END_OF_MEDIA, PlaybackEvent.ERROR)]
        self.assertTrue(all(d.get("uri") == self.uri_a for d in ends),
                        f"late event: {self._describe(events)}")
