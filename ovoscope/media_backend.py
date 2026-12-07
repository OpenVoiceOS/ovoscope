"""Conformance tests for MediaBackend v2 plugins.

``MediaBackendConformanceHarness`` checks the events that a backend reports
through ``report(PlaybackEvent, **data)`` against the rules in
``ovos_plugin_manager.templates.media``. A plugin subclasses it and supplies a
driver for its own fake player.
"""
from __future__ import annotations

import threading
import unittest
from typing import Any, Callable, ClassVar, Dict, List, Optional, Set, Tuple

from ovos_plugin_manager.templates.media import PlaybackEvent

RecordedEvent = Tuple[PlaybackEvent, Dict[str, Any]]
END_EVENTS = (PlaybackEvent.END_OF_MEDIA, PlaybackEvent.ERROR)


class EventRecorder:
    """Reporter for ``bind_event_reporter`` that keeps every call in order.

    Recorders that share a ``cond`` wake each other's waiters.
    """

    def __init__(self, cond: Optional[threading.Condition] = None):
        self.events: List[RecordedEvent] = []
        self._cond = cond or threading.Condition()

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

    def wait_for(self, event: PlaybackEvent, mark: int, timeout: float,
                 abort: Optional[Callable[[], bool]] = None
                 ) -> Optional[RecordedEvent]:
        """First ``event`` at or after ``mark``, or None after ``timeout``
        or as soon as ``abort()`` is true."""
        def find():
            for recorded in self.events[mark:]:
                if recorded[0] is event:
                    return recorded
            return None

        with self._cond:
            self._cond.wait_for(
                lambda: find() is not None or (abort is not None and abort()),
                timeout)
            return find()


def _late_stop_threads() -> Set[threading.Thread]:
    """The live helper threads that the template starts to stop a late
    start."""
    return {t for t in threading.enumerate()
            if t.name == "MediaBackend-late-stop"}


class MediaBackendConformanceHarness(unittest.TestCase):
    """Base class for the MediaBackend v2 event contract.

    A subclass that defines ``make_backend`` is collected by pytest. A base
    class without it is not.

    Driver, required: ``make_backend()`` (a backend on the plugin's fake
    player), ``finish_track()`` (the fake player ends the current track) and
    ``fail_track()`` (the fake player fails during the current track).

    Driver, optional hooks: ``fail_next_start()``,
    ``late_event_from(uri)``, ``hold_next_start()`` with
    ``release_start()``, ``wait_ready()`` (called by ``start()`` after
    ``TRACK_START``) and ``settle()`` (blocks until the fake player has no
    work left).

    Class flags: ``SUPPORTS_PAUSE`` (``None`` reads ``can_pause``),
    ``SUPPORTS_FAILED_START``, ``SUPPORTS_LATE_EVENT``,
    ``SUPPORTS_TRACK_ERROR``, ``LATE_EVENT_IS_REPORTED``, ``REQUIRE_STOPPED``,
    ``REQUIRE_PAUSED`` and the opt-in checks ``CHECK_FAILED_START_ORDER``,
    ``CHECK_RESUME_NO_TRACK_START``, ``CHECK_STOP_WHILE_PAUSED``,
    ``CHECK_FAILED_START_WHILE_PLAYING``, ``CHECK_REPLAY`` and
    ``CHECK_STOP_BEFORE_START``. ``docs/media-backend-conformance.md`` has
    the detail.

    The harness does not sleep: it waits for an expected event up to
    ``event_timeout`` seconds.
    """

    __test__ = False

    SUPPORTS_PAUSE: ClassVar[Optional[bool]] = None
    SUPPORTS_FAILED_START: ClassVar[bool] = False
    SUPPORTS_LATE_EVENT: ClassVar[bool] = False
    SUPPORTS_TRACK_ERROR: ClassVar[bool] = True
    LATE_EVENT_IS_REPORTED: ClassVar[bool] = False
    REQUIRE_STOPPED: ClassVar[bool] = False
    REQUIRE_PAUSED: ClassVar[bool] = False
    CHECK_FAILED_START_ORDER: ClassVar[bool] = False
    CHECK_RESUME_NO_TRACK_START: ClassVar[bool] = False
    CHECK_STOP_WHILE_PAUSED: ClassVar[bool] = False
    CHECK_FAILED_START_WHILE_PLAYING: ClassVar[bool] = False
    CHECK_REPLAY: ClassVar[bool] = False
    CHECK_STOP_BEFORE_START: ClassVar[bool] = False
    event_timeout: ClassVar[float] = 5.0
    uri_a: ClassVar[str] = "file:///ovoscope/track_a.wav"
    uri_b: ClassVar[str] = "file:///ovoscope/track_b.wav"

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.__test__ = cls.make_backend is not MediaBackendConformanceHarness.make_backend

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

    def hold_next_start(self) -> None:
        """The fake player does not start the next track until
        ``release_start()``."""

    def release_start(self) -> None:
        """The fake player starts the track that ``hold_next_start()`` held."""

    def wait_ready(self) -> None:
        """Block until the fake player is ready for the verbs of a started
        track."""

    def settle(self) -> None:
        """Block until the backend has reported everything it will report."""

    # fixture ------------------------------------------------------------

    def setUp(self) -> None:
        if type(self) is MediaBackendConformanceHarness:
            self.skipTest("abstract harness: subclass it with a driver")
        self._other_late_stops = _late_stop_threads()
        cond = threading.Condition()
        self.raw = EventRecorder(cond)
        self.recorder = EventRecorder(cond)
        self.backend = self.make_backend()
        self.addCleanup(self._assert_end_events_carry_uri)
        self.backend.bind_event_reporter(self.recorder)
        self.addCleanup(self.backend.shutdown)
        template_report = self.backend.report

        def report(event: PlaybackEvent, **data) -> None:
            self.raw(event, **data)
            template_report(event, **data)

        self.backend.report = report

    def _require(self, capability: str) -> None:
        value = getattr(self, capability)
        if capability == "SUPPORTS_PAUSE" and value is None:
            value = self.backend.can_pause
        if not value:
            self.skipTest(f"{type(self).__name__} does not declare {capability}")

    def _describe(self, events: List[RecordedEvent]) -> str:
        return "[" + ", ".join(f"{e.name} {d}" for e, d in events) + "]"

    def _reported_without_uri(self) -> List[str]:
        """Names of the end events that the backend reported with no uri in
        this test. The template dropped them."""
        return [e.name for e, d in self.raw.since(0)
                if e in END_EVENTS and not d.get("uri")]

    def _assert_end_events_carry_uri(self) -> None:
        """report(): "Plugins MUST attach the uri ... END_OF_MEDIA and
        ERROR". Runs after each test, after the backend shutdown."""
        self.assertEqual(
            self._reported_without_uri(), [],
            f"{type(self.backend).__name__} reported an end event without "
            f"a uri; the template dropped it")

    def wait_event(self, event: PlaybackEvent, mark: int) -> Dict[str, Any]:
        """Data of the first ``event`` after ``mark``; fail on timeout, or at
        once when the backend reported it with no uri."""
        found = self.recorder.wait_for(
            event, mark, self.event_timeout,
            abort=lambda: event.name in self._reported_without_uri())
        if found is None:
            if event.name in self._reported_without_uri():
                self.fail(f"{type(self.backend).__name__} reported "
                          f"{event.name} without a uri; the template dropped it")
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
        self.wait_ready()
        return mark

    def _stop(self, mark: int) -> bool:
        """``stop()``; with ``REQUIRE_STOPPED``, a stop that took reports
        ``STOPPED``."""
        stopped = self.backend.stop()
        if stopped and self.REQUIRE_STOPPED:
            self.wait_event(PlaybackEvent.STOPPED, mark)
        return stopped

    # contract -----------------------------------------------------------

    def test_end_of_media_carries_uri(self):
        """report(): "Plugins MUST attach the uri ... END_OF_MEDIA"."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.finish_track()
        data = self.wait_event(PlaybackEvent.END_OF_MEDIA, mark)
        self.assertEqual(data.get("uri"), self.uri_a,
                         f"recorded: {self._describe(self.recorder.since(0))}")

    def test_error_carries_uri(self):
        """report(): "Plugins MUST attach the uri ... ERROR"."""
        self._require("SUPPORTS_TRACK_ERROR")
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
        self._stop(mark)
        self.settle()
        self._assert_only_stopped(self.recorder.since(mark))

    def test_stop_during_track_switch_reports_only_stopped(self):
        """report_track_end(): "stop() was called ...: reports STOPPED".

        The end of the replaced track may report too, with its own uri."""
        self.start(self.uri_a)
        self.assertTrue(self.backend.load_track(self.uri_b))
        self.backend.play()
        mark = self.recorder.mark()
        self._stop(mark)
        self._settle_stop()
        self._assert_stop_events(self.recorder.since(mark), self.uri_a)

    def test_stop_before_track_start_reports_only_stopped(self):
        """Opt-in: a stop() before the TRACK_START does not leak into the
        next track. stop(): the first TRACK_START after it is "not
        forwarded"; report_track_end(): "stop() was called ...: reports
        STOPPED"."""
        self._require("CHECK_STOP_BEFORE_START")
        self.hold_next_start()
        self.assertTrue(self.backend.load_track(self.uri_a))
        self.backend.play()
        mark = self.recorder.mark()
        stopped = self._stop_held_start()
        self.release_start()
        if stopped and self.REQUIRE_STOPPED:
            self.wait_event(PlaybackEvent.STOPPED, mark)
        self._settle_stop()
        self._assert_stop_events(self.recorder.since(mark), None)
        mark = self.recorder.mark()
        self.start(self.uri_b)
        self.finish_track()
        data = self.wait_event(PlaybackEvent.END_OF_MEDIA, mark)
        self.assertEqual(data.get("uri"), self.uri_b,
                         f"recorded: {self._describe(self.recorder.since(0))}")

    def test_stop_while_paused_reports_only_stopped(self):
        """Opt-in: report_track_end(): "stop() was called ...: reports
        STOPPED"."""
        self._require("SUPPORTS_PAUSE")
        self._require("CHECK_STOP_WHILE_PAUSED")
        self.start(self.uri_a)
        self.backend.pause()
        self.settle()
        mark = self.recorder.mark()
        self.assertTrue(self._stop(mark), "stop() while paused: not True")
        self.settle()
        self._assert_only_stopped(self.recorder.since(mark))

    def _settle_stop(self) -> None:
        """``settle()``, then wait for the helper threads that the template
        started in this test to stop a late start, then ``settle()`` again.
        The player can confirm the start while the first ``settle()`` waits,
        so the helper can start there."""
        self.settle()
        for thread in _late_stop_threads() - self._other_late_stops:
            thread.join(self.event_timeout)
            if thread.is_alive():
                self.fail(f"the late stop of the template did not end "
                          f"within {self.event_timeout}s")
        self.settle()

    def _stop_held_start(self) -> bool:
        """``stop()`` while the fake player holds the start. A ``stop()``
        that waits for the held start fails the test, and one that raises
        fails it with that exception."""
        result: List[bool] = []
        errors: List[Exception] = []

        def stop() -> None:
            try:
                result.append(self.backend.stop())
            except Exception as error:
                errors.append(error)

        stopper = threading.Thread(target=stop, daemon=True)
        stopper.start()
        stopper.join(self.event_timeout)
        if errors:
            self.release_start()
            raise errors[0]
        if not result:
            self.release_start()
            self.fail(f"stop() did not return within {self.event_timeout}s "
                      f"while the fake player held the start")
        return result[0]

    def _assert_only_stopped(self, events: List[RecordedEvent]) -> None:
        others = [e for e, _ in events if e is not PlaybackEvent.STOPPED]
        self.assertEqual(others, [],
                         f"after stop(): {self._describe(events)}")

    def _assert_stop_events(self, events: List[RecordedEvent],
                            earlier_uri: Optional[str]) -> None:
        """Events after a stop() that races a track start: STOPPED, a
        TRACK_START that a STOPPED follows, and an end event that names
        ``earlier_uri``."""
        names = [e for e, _ in events]
        for index, name in enumerate(names):
            if name is PlaybackEvent.TRACK_START:
                self.assertIn(PlaybackEvent.STOPPED, names[index:],
                              f"after stop(): {self._describe(events)}")
        others = [e for e, d in events
                  if e not in (PlaybackEvent.STOPPED, PlaybackEvent.TRACK_START)
                  and not (e in END_EVENTS and earlier_uri is not None
                           and d.get("uri") == earlier_uri)]
        self.assertEqual(others, [],
                         f"after stop(): {self._describe(events)}")

    def test_failed_start_error_carries_uri(self):
        """report(): "Plugins MUST attach the uri ... ERROR"."""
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

    def test_failed_start_while_playing_names_new_track(self):
        """report(): "Plugins MUST attach the uri of the track the event
        belongs to"; the failed start belongs to the new track."""
        self._require("SUPPORTS_FAILED_START")
        self._require("CHECK_FAILED_START_WHILE_PLAYING")
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.fail_next_start()
        if not self.backend.load_track(self.uri_b):
            self.settle()
            events = self.recorder.since(mark)
            self.assertEqual([e for e, d in events if d.get("uri") == self.uri_b],
                             [], f"load_track: 'Reports nothing': "
                                 f"{self._describe(events)}")
            return
        self.backend.play()
        self.wait_event(PlaybackEvent.ERROR, mark)
        self.settle()
        events = self.recorder.since(mark)
        text = f"failed start while playing: {self._describe(events)}"
        error_uris = [d.get("uri") for e, d in events
                      if e is PlaybackEvent.ERROR]
        self.assertTrue(set(error_uris) <= {self.uri_a, self.uri_b}, text)
        self.assertIn(self.uri_b, error_uris, text)
        self.assertEqual([d.get("uri") for e, d in events
                          if e is PlaybackEvent.END_OF_MEDIA
                          and d.get("uri") != self.uri_a], [], text)
        if self.CHECK_FAILED_START_ORDER:
            self.assertEqual([e for e, d in events
                              if e is PlaybackEvent.TRACK_START
                              and d.get("uri") == self.uri_b], [], text)

    def test_pause_resume_order(self):
        """PlaybackEvent: PAUSED and RESUMED are "observation-only and optional"."""
        names = [e for e, _ in self._pause_resume()]
        paused = PlaybackEvent.PAUSED in names
        resumed = PlaybackEvent.RESUMED in names
        if self.REQUIRE_PAUSED:
            self.assertTrue(paused and resumed,
                            f"pause/resume: {self._describe(self.recorder.since(0))}")
        if paused and resumed:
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
        """report(): the uri lets the daemon "detect and drop a stale event"."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.start(self.uri_b)
        self.settle()
        events = self.recorder.since(mark)
        wrong = [(e, d) for e, d in events
                 if e in END_EVENTS and d.get("uri") != self.uri_a]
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
        ends = [d for e, d in events if e in END_EVENTS]
        if self.LATE_EVENT_IS_REPORTED:
            self.assertTrue(ends, f"no late event: {self._describe(events)}")
        self.assertTrue(all(d.get("uri") == self.uri_a for d in ends),
                        f"late event: {self._describe(events)}")

    def test_replay_reports_each_end(self):
        """Opt-in: the template does not state a rule for a replay."""
        self._require("CHECK_REPLAY")
        for _ in range(2):
            self.start(self.uri_a)
            mark = self.recorder.mark()
            self.finish_track()
            data = self.wait_event(PlaybackEvent.END_OF_MEDIA, mark)
            self.assertEqual(data.get("uri"), self.uri_a)
        self.settle()
        names = [e for e, _ in self.recorder.since(0)]
        counts = {e: names.count(e) for e in PlaybackEvent}
        self.assertEqual(
            (counts[PlaybackEvent.TRACK_START],
             counts[PlaybackEvent.END_OF_MEDIA],
             counts[PlaybackEvent.ERROR], counts[PlaybackEvent.STOPPED]),
            (2, 2, 0, 0), f"replay: {self._describe(self.recorder.since(0))}")
