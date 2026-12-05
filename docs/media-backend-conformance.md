# MediaBackend Conformance Testing

`MediaBackendConformanceHarness` (`ovoscope.media_backend`) checks the events that a MediaBackend v2 plugin reports. The plugin calls `report(PlaybackEvent, **data)`, and the harness compares each call with the rules in `ovos_plugin_manager.templates.media`. The harness runs the backend alone, with the plugin's own fake player. It needs no daemon and no bus.

The harness needs `ovos-plugin-manager>=3.0.0a1`, the first version with `PlaybackEvent`.

For the `ovos-media` player daemon, see [media-testing.md](media-testing.md).

## Write a conformance test

1. Subclass `MediaBackendConformanceHarness`.
2. Implement `make_backend()`. Return a backend that uses the fake player of the plugin.
3. Implement `finish_track()` and `fail_track()`. Each one makes the fake player end the current track: a natural end, or an error.
4. Declare each optional capability that the backend has, and implement its driver method.
5. Run the test module with `pytest` or `unittest`.

This example is a complete test module. The toy backend reports from its verbs and from the callbacks of its player.

```python
from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent

from ovoscope.media_backend import MediaBackendConformanceHarness


class ToyBackend(AudioPlayerBackend):
    uri = None
    playing = False

    def supported_uris(self):
        return ["file"]

    def load_track(self, uri, metadata=None):
        self.uri = uri
        return True

    def play(self):
        self.playing = True
        self.report(PlaybackEvent.TRACK_START, uri=self.uri)

    def _stop(self):
        was_playing, self.playing = self.playing, False
        if was_playing:
            self.report_track_end(uri=self.uri)
        return was_playing

    def pause(self):
        pass

    def resume(self):
        pass

    def on_player_end(self, uri, error=None):
        self.playing = False
        self.report_track_end(uri=uri, error=error)


class TestToyBackend(MediaBackendConformanceHarness):
    SUPPORTS_LATE_EVENT = True

    def make_backend(self):
        return ToyBackend()

    def finish_track(self):
        self.backend.on_player_end(self.backend.uri)

    def fail_track(self):
        self.backend.on_player_end(self.backend.uri, error="decode error")

    def late_event_from(self, uri):
        self.backend.on_player_end(uri)
```

The test `test_docs_example_passes` in `test/unittests/test_media_backend.py` runs this example.

`pytest` collects only the subclasses. The base class sets `__test__ = False`, and each subclass gets `__test__ = True`.

## Driver

| Member | Kind | Description |
|---|---|---|
| `make_backend()` | required | Returns the backend under test. The harness binds its reporter and calls `shutdown()` after each test. |
| `finish_track()` | required | The fake player ends the current track naturally. |
| `fail_track()` | required | The fake player fails during the current track. |
| `fail_next_start()` | with `SUPPORTS_FAILED_START` | The next `load_track()` or `play()` fails. |
| `late_event_from(uri)` | with `SUPPORTS_LATE_EVENT` | The fake player sends an end event for the earlier track `uri`, after the next track started. |
| `settle()` | optional | Blocks until the backend has reported all its events. The default does nothing. |

`late_event_from(uri)` makes the fake player send the event that a real player sends late, for example the end callback of the old track. A player that never sends an end event twice for one track has no late event. Do not declare `SUPPORTS_LATE_EVENT` for it, and do not make the fake send an event that the real player never sends.

When the backend plays each track on its own thread, `settle()` must wait until each thread that can still report has reported. A thread of a track that still plays does not end, so do not join it. Wait for a condition instead, for example the state flag that the thread sets before it reports. A backend that reports on the caller's thread needs no `settle()`.

| Class attribute | Default | Description |
|---|---|---|
| `SUPPORTS_PAUSE` | `None` | `pause()` and `resume()` work. `None` uses the `can_pause` attribute of the backend, which `MediaBackend` sets to `True`. |
| `SUPPORTS_FAILED_START` | `False` | The driver implements `fail_next_start()`. |
| `SUPPORTS_LATE_EVENT` | `False` | The driver implements `late_event_from(uri)`. |
| `CHECK_FAILED_START_ORDER` | `False` | Runs `test_failed_start_reports_no_track_start`. The template does not state this rule. |
| `CHECK_RESUME_NO_TRACK_START` | `False` | Runs `test_pause_resume_reports_no_track_start`. The template does not state this rule. |
| `event_timeout` | `5.0` | Seconds to wait for an expected event. |
| `uri_a`, `uri_b` | `file:///ovoscope/track_a.wav`, `file:///ovoscope/track_b.wav` | The two tracks that the tests load. |

A test for a capability that the subclass does not declare is skipped. The reason names the capability, for example `TestToyBackend does not declare SUPPORTS_FAILED_START`.

The harness does not sleep. It waits for an expected event up to `event_timeout` seconds. When the event does not come, the failure message lists every recorded event with its data.

### Members for your own tests

| Member | Description |
|---|---|
| `self.backend` | The backend that `make_backend()` returned. |
| `self.recorder` | The `EventRecorder` bound to the backend. `events` holds each `(PlaybackEvent, data)` pair in order. `mark()` gives the index of the next event, and `since(mark)` gives the events from that index. |
| `self.wait_event(event, mark)` | Waits for the first `event` after `mark` and returns its data. Fails after `event_timeout`. |
| `self.start(uri)` | Calls `load_track(uri)` and `play()`, waits for `TRACK_START`, and returns the mark from before the load. |

An override of `setUp()` must call `super().setUp()` first. That call makes the backend and binds the recorder.

## Contract

Each test quotes the template clause that it checks in its docstring. The clauses are in `ovos_plugin_manager/templates/media.py`. The harness treats each SHOULD clause of the template as a requirement. Thus a backend that reports `END_OF_MEDIA` or `ERROR` with no uri fails.

| Rule | Template clause | Test |
|---|---|---|
| `END_OF_MEDIA` carries the uri of the track that ended. | `MediaBackend.report`: "Plugins SHOULD attach the uri of the track the event belongs to when reporting END_OF_MEDIA and ERROR" | `test_end_of_media_carries_uri` |
| `ERROR` carries the uri, and `error` is a string. | `MediaBackend.report`, and `PlaybackEvent.ERROR`: "its value is always a string" | `test_error_carries_uri` |
| After `stop()`, the only event is `STOPPED`. | `MediaBackend.report_track_end`: "stop() was called since the last report: reports STOPPED" | `test_stop_reports_only_stopped` |
| A `stop()` while the next track starts reports only `STOPPED`. A `TRACK_START` of the next track is allowed when a `STOPPED` follows it. | `MediaBackend.report_track_end`, as above | `test_stop_during_track_switch_reports_only_stopped` |
| A failed start reports `ERROR` with the uri. A `load_track()` that returns `False` reports nothing. | `MediaBackend.report`, and `MediaBackend.load_track`: "Reports nothing" | `test_failed_start_error_carries_uri` |
| A failed start reports no `TRACK_START`. Opt-in. | None. The template does not give an order for a failed start. | `test_failed_start_reports_no_track_start` |
| When `pause()` then `resume()` reports `PAUSED` and `RESUMED`, `PAUSED` comes first. | `PlaybackEvent`: "PAUSED and RESUMED are observation-only and optional" | `test_pause_resume_order` |
| `pause()` then `resume()` reports no `TRACK_START`. Opt-in. | None. The template does not state it. | `test_pause_resume_reports_no_track_start` |
| During a switch to a second track, an `END_OF_MEDIA` or `ERROR` names the first track. | `MediaBackend.report`: the uri lets the daemon "detect and drop a stale event" | `test_switch_end_events_name_first_track` |
| A late end event of an earlier track carries the uri of that track. | `MediaBackend.report`: "a late callback from a previous track's watcher thread" | `test_late_event_carries_earlier_uri` |

A `TRACK_START` reported after `stop()` clears the stop flag of the template (`MediaBackend.report`). Then `report_track_end` reports `END_OF_MEDIA`, not `STOPPED`. Thus a backend whose start can report after `stop()` must report `STOPPED` itself.

### Not checked

The template does not state these rules, so the harness has no test for them:

- `STOPPED` reported two times after one `stop()`.
- A second end event (`END_OF_MEDIA` or `ERROR`) after a natural end.
- A `stop()` that reports nothing, or a `_stop()` that returns `False`.
- A `uri` on `TRACK_START`, `STOPPED`, `PAUSED` or `RESUMED`.
- `TRACK_START` once for each track.
- An event that comes after `settle()` returns, when the driver does not override `settle()`.

## See also

- `MediaBackend`, `PlaybackEvent` (`ovos_plugin_manager.templates.media`)
- The daemon side of the contract: `docs/backend-events.md` in `ovos-media`
- Player-side harness: [media-testing.md](media-testing.md)

---
[← Media Provider Testing](media-provider-testing.md) · [Home](../README.md) · [OCP →](ocp.md)
