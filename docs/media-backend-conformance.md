# MediaBackend Conformance Testing

`MediaBackendConformanceHarness` (`ovoscope.media_backend`) checks the events that a MediaBackend v2 plugin reports. The plugin calls `report(PlaybackEvent, **data)`, and the harness compares each call with the rules in `ovos_plugin_manager.templates.media`. The harness runs the backend alone, with the plugin's own fake player. It needs no daemon and no bus.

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
    supports_pause = True
    supports_late_event = True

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

`pytest` also collects the imported base class. Its tests show as skipped, with the reason `abstract harness: subclass it with a driver`.

## Driver

| Member | Kind | Description |
|---|---|---|
| `make_backend()` | required | Returns the backend under test. The harness binds its reporter and calls `shutdown()` after each test. |
| `finish_track()` | required | The fake player ends the current track naturally. |
| `fail_track()` | required | The fake player fails during the current track. |
| `fail_next_start()` | with `supports_failed_start` | The next `load_track()` or `play()` fails. |
| `late_event_from(uri)` | with `supports_late_event` | The fake player sends an end event for the earlier track `uri`, after the next track started. |
| `settle()` | optional | Blocks until the backend has reported all its events. Override it when the backend reports from a thread, for example with `Thread.join()`. The default does nothing. |

| Class attribute | Default | Description |
|---|---|---|
| `supports_pause` | `False` | `pause()` and `resume()` work. |
| `supports_failed_start` | `False` | The driver implements `fail_next_start()`. |
| `supports_late_event` | `False` | The driver implements `late_event_from(uri)`. |
| `check_failed_start_order` | `False` | Runs `test_failed_start_reports_no_track_start`. The template does not state this rule, so it is opt-in. |
| `event_timeout` | `5.0` | Seconds to wait for an expected event. |
| `uri_a`, `uri_b` | `file:///ovoscope/track_a.wav`, `file:///ovoscope/track_b.wav` | The two tracks that the tests load. |

A test for a capability that the subclass does not declare is skipped. The reason names the capability, for example `TestToyBackend does not declare supports_failed_start`.

The harness does not sleep. It waits for an expected event up to `event_timeout` seconds. When the event does not come, the failure message lists every recorded event with its data.

## Contract

Each test quotes the template clause that it checks in its docstring. The clauses are in `ovos_plugin_manager/templates/media.py`.

| Rule | Template clause | Test |
|---|---|---|
| `END_OF_MEDIA` carries the uri of the track that ended. | `MediaBackend.report`: "Plugins SHOULD attach the uri of the track the event belongs to when reporting END_OF_MEDIA and ERROR" | `test_end_of_media_carries_uri` |
| `ERROR` carries the uri, and `error` is a string. | `MediaBackend.report`, and `PlaybackEvent.ERROR`: "its value is always a string" | `test_error_carries_uri` |
| After `stop()`, the only event is `STOPPED`. | `MediaBackend.report_track_end`: "stop() was called since the last report: reports STOPPED" | `test_stop_reports_only_stopped` |
| A `stop()` while the next track starts reports only `STOPPED`. | `MediaBackend.report_track_end`, as above | `test_stop_during_track_switch_reports_only_stopped` |
| A failed start reports `ERROR` with the uri. A `load_track()` that returns `False` reports nothing. | `MediaBackend.report`, and `MediaBackend.load_track`: "Reports nothing" | `test_failed_start_error_carries_uri` |
| A failed start reports no `TRACK_START`. Opt-in. | None. The template does not give an order for a failed start. | `test_failed_start_reports_no_track_start` |
| `pause()` then `resume()` reports only `PAUSED` and `RESUMED`, in that order, or nothing. | `PlaybackEvent`: "PAUSED and RESUMED are observation-only and optional" | `test_pause_resume_reports_no_track_start` |
| During a switch to a second track, an `END_OF_MEDIA` or `ERROR` names the first track. | `MediaBackend.report`: the uri lets the daemon "detect and drop a stale event" | `test_switch_end_events_name_first_track` |
| A late end event of an earlier track carries the uri of that track. | `MediaBackend.report`: "a late callback from a previous track's watcher thread" | `test_late_event_carries_earlier_uri` |

## See also

- `MediaBackend`, `PlaybackEvent` (`ovos_plugin_manager.templates.media`)
- The daemon side of the contract: `docs/backend-events.md` in `ovos-media`
- Player-side harness: [media-testing.md](media-testing.md)

---
[← Media Provider Testing](media-provider-testing.md) · [Home](../README.md) · [OCP →](ocp.md)
