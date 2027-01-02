# Media backend conformance

<!-- agent-hint
covers: MediaBackendConformanceHarness, its hooks, flags and checks
source: ovoscope/media_backend.py, test/unittests/test_media_backend.py
generated: no
verify: python3 docs/check_examples.py
see: media-fakes.md, media-testing.md
-->

`MediaBackendConformanceHarness` (`ovoscope.media_backend`) checks the events that a MediaBackend v2 plugin reports. The plugin calls `report(PlaybackEvent, **data)`, and the harness compares each call with the rules in `ovos_plugin_manager.templates.media`. The harness runs the backend alone, with the plugin's own fake player. It needs no daemon and no bus.

The harness needs `ovos-plugin-manager>=3.2.4a2`. That version drops an `END_OF_MEDIA` or `ERROR` report with no uri, and does not forward the `TRACK_START` of a play that `stop()` ended before the start. It reports `STOPPED` for each track that one `stop()` ends. Install it with the `media` extra.

For the `ovos-media` player daemon, see [media-testing.md](media-testing.md).

## Write a conformance test

1. Subclass `MediaBackendConformanceHarness`.
2. Implement `make_backend()`. Return a backend that uses the fake player of the plugin.
3. Implement `finish_track()` and `fail_track()`. Each one makes the fake player end the current track: a natural end, or an error. A player with no error during a track sets `SUPPORTS_TRACK_ERROR = False` and skips `fail_track()`.
4. Declare each optional capability that the backend has, and implement its hook.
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

`pytest` collects only the subclasses. The base class sets `__test__ = False`, and each subclass that has a `make_backend()` gets `__test__ = True`.

## Driver

### Hooks

| Hook | Required | When the harness calls it |
|---|---|---|
| `make_backend()` | required | In `setUp()`. Returns the backend under test. The harness binds its reporter and calls `shutdown()` after each test. |
| `finish_track()` | required | The fake player ends the current track naturally. |
| `fail_track()` | with `SUPPORTS_TRACK_ERROR` | The fake player fails during the current track. |
| `fail_next_start()` | with `SUPPORTS_FAILED_START` | The next `load_track()` or `play()` fails. |
| `late_event_from(uri)` | with `SUPPORTS_LATE_EVENT` | The fake player sends an end event for the earlier track `uri`, after the next track started. |
| `hold_next_start()` | with `CHECK_STOP_BEFORE_START` | The fake player does not start the next track until `release_start()`. |
| `release_start()` | with `CHECK_STOP_BEFORE_START` | The fake player starts the held track. |
| `wait_ready()` | optional | `start()` calls it after it saw `TRACK_START`. It returns at once by default. |
| `settle()` | optional | Blocks until the backend has reported all its events. It returns at once by default. |

### Flags

Each flag is a class attribute. The kind says why the flag exists:

- `capability`: the plugin has the feature or not. The flag stays.
- `MUST, off until every plugin passes`: the template states a MUST, and a plugin that does not pass it yet can keep the check off. The flag is temporary.
- `rule that the template states`: the template states the rule and handles the case. A plugin can still break the check, and it can keep the check off until its fake player can drive it.
- `rule that the template does not state`: a rule of the harness, for plugins that choose to follow it.

| Flag | Default | Kind | Effect |
|---|---|---|---|
| `SUPPORTS_PAUSE` | `None` | capability | `pause()` and `resume()` work. `None` uses the `can_pause` attribute of the backend, which `MediaBackend` sets to `True`. |
| `SUPPORTS_FAILED_START` | `False` | capability | The driver implements `fail_next_start()`. |
| `SUPPORTS_LATE_EVENT` | `False` | capability | The driver implements `late_event_from(uri)`. |
| `SUPPORTS_TRACK_ERROR` | `True` | capability | The player reports an error during a track. `False` skips `test_error_carries_uri`, and `fail_track()` is not needed. |
| `LATE_EVENT_IS_REPORTED` | `False` | capability | The backend reports the late end event of an earlier track. `test_late_event_carries_earlier_uri` then fails when no end event arrives. A backend can drop that event itself, and that is correct. |
| `REQUIRE_PAUSED` | `False` | capability | `test_pause_resume_order` fails when `PAUSED` or `RESUMED` is absent. The template calls these events optional. |
| `REQUIRE_STOPPED` | `False` | rule that the template does not state | After a `stop()` that returns `True`, each stop check waits for one `STOPPED` and fails when none arrives. |
| `CHECK_FAILED_START_ORDER` | `False` | rule that the template does not state | Runs `test_failed_start_reports_no_track_start`. |
| `CHECK_RESUME_NO_TRACK_START` | `False` | rule that the template does not state | Runs `test_pause_resume_reports_no_track_start`. |
| `CHECK_STOP_WHILE_PAUSED` | `False` | rule that the template does not state | Runs `test_stop_while_paused_reports_only_stopped`. Needs pause. |
| `CHECK_STOP_BEFORE_START` | `False` | rule that the template states | Runs `test_stop_before_track_start_reports_only_stopped`. Needs `hold_next_start()` and `release_start()`. |
| `CHECK_REPLAY` | `False` | rule that the template does not state | Runs `test_replay_reports_each_end`. |
| `CHECK_FAILED_START_WHILE_PLAYING` | `False` | MUST, off until every plugin passes | Runs `test_failed_start_while_playing_names_new_track`. Needs `fail_next_start()`. The `ERROR` of the failed start must carry the uri of the new track. With `CHECK_FAILED_START_ORDER`, the check also fails on a `TRACK_START` of the new track, which is a rule that the template does not state. |
| `event_timeout` | `5.0` | not a rule | Seconds to wait for an expected event. |
| `uri_a`, `uri_b` | `file:///ovoscope/track_a.wav`, `file:///ovoscope/track_b.wav` | not a rule | The two tracks that the tests load. |

A test for a capability that the subclass does not declare is skipped. The reason names the flag, for example `TestToyBackend does not declare SUPPORTS_FAILED_START`.

A driver that defines only `make_backend()`, `finish_track()` and `fail_track()` runs these checks: `test_end_of_media_carries_uri`, `test_error_carries_uri`, `test_stop_reports_only_stopped`, `test_stop_during_track_switch_reports_only_stopped`, `test_pause_resume_order` and `test_switch_end_events_name_first_track`. The other tests are skipped.

A plugin subclass is collected by `pytest` when it defines `make_backend()` itself or inherits it from a base class other than the harness. A base class without `make_backend()` is not collected.

The harness does not sleep. It waits for an expected event up to `event_timeout` seconds. When the event does not come, the failure message lists every recorded event with its data. When the backend reports `END_OF_MEDIA` or `ERROR` with no uri, the template drops the report. Each test then fails, also a test that does not wait for that event: the harness reads every `report()` call after the test and after the shutdown of the backend. A check that waits for the dropped event fails at once, with a message that names the event.

### Members for your own tests

| Member | Description |
|---|---|
| `self.backend` | The backend that `make_backend()` returned. |
| `self.recorder` | The `EventRecorder` bound to the backend. It holds each event that the template passes on. `events` holds each `(PlaybackEvent, data)` pair in order. `mark()` gives the index of the next event, and `since(mark)` gives the events from that index. |
| `self.raw` | The `EventRecorder` of every `report()` call, also the calls that the template drops. |
| `self.wait_event(event, mark)` | Waits for the first `event` after `mark` and returns its data. Fails after `event_timeout`. |
| `self.start(uri)` | Calls `load_track(uri)` and `play()`, waits for `TRACK_START`, calls `wait_ready()`, and returns the mark from before the load. |

An override of `setUp()` must call `super().setUp()` first. That call makes the backend and binds the recorder.

### Write a driver

**Uris.** The tests load `file:///ovoscope/track_a.wav` and `file:///ovoscope/track_b.wav`. When the backend does not play `file://` uris, override `uri_a` and `uri_b` with two uris that it accepts, for example `http://localhost/a.mp3`. The two uris must differ.

**Patch the player class.** Patch the class of the player for the whole test inside `make_backend()`, and stop the patch with `self.addCleanup(patcher.stop)`. A patch that ends before the test ends leaves the backend with the real player.

**Fake player.** [media-fakes.md](media-fakes.md) has two fake players, `PlayerThread` and `FakePopen`, that follow these rules. The fake answers on another thread when the real player starts on another thread. The fake must not reach the state "playing" inside `play()` in that case. The backend then sees the same order of calls and reports as in production.

**Settle.** When the backend starts a thread for each track, `settle()` must wait until each thread that can still report has reported. A thread of a track that still plays does not end, so do not join it. Wait for a condition instead, for example the state flag that the thread sets before it reports. A backend that reports on the caller's thread needs no `settle()`.

**Held starts.** `hold_next_start()` holds the start inside the fake player, at a point where `stop()` still returns: the check calls `stop()` while the start is held, and it fails when `stop()` does not return within `event_timeout`. A fake that waits for `release_start()` blocks a thread. When a test fails, the fake must release the held thread before the backend shuts down. Register that release with `self.addCleanup()` after `super().setUp()`. The harness registers `backend.shutdown` in `setUp()`, and cleanups run in reverse order, so the later release runs first.

**Late events.** `late_event_from(uri)` makes the fake player send the event that a real player sends late, for example the end callback of the old track. A player that never sends an end event twice for one track has no late event. Do not declare `SUPPORTS_LATE_EVENT` for it, and do not make the fake send an event that the real player never sends.

## Contract

Each test quotes the template clause that it checks in its docstring. The clauses are in `ovos_plugin_manager/templates/media.py`. The template says "Plugins MUST attach the `uri` of the track the event belongs to when reporting `PlaybackEvent.END_OF_MEDIA` and `PlaybackEvent.ERROR`", and so a backend that reports either one with no uri fails each test in which it does so.

| Rule | Template clause | Test |
|---|---|---|
| `END_OF_MEDIA` carries the uri of the track that ended. | `MediaBackend.report`: "Plugins MUST attach the `uri` of the track the event belongs to" | `test_end_of_media_carries_uri` |
| `ERROR` carries the uri, and `error` is a string. | `MediaBackend.report`, and `PlaybackEvent.ERROR`: "its value is always a string" | `test_error_carries_uri` |
| After `stop()`, the only event is `STOPPED`. | `MediaBackend.report_track_end`: "`stop()` was called since the last report, or `stop()` ended the current play: reports `PlaybackEvent.STOPPED`" | `test_stop_reports_only_stopped` |
| A `stop()` while the next track starts reports only `STOPPED`: no `TRACK_START` follows it. An end event that names the replaced track is allowed. | `MediaBackend.stop`: "the first `TRACK_START` that arrives before the next `load_track()` or `play()` call and within 30 seconds is not forwarded"; `MediaBackend.report_track_end`, as above | `test_stop_during_track_switch_reports_only_stopped` |
| A `stop()` before the next track started reports only `STOPPED`, and the end of the track that starts later is `END_OF_MEDIA` with its own uri. Opt-in. | `MediaBackend.stop`: "the first `TRACK_START` that arrives before the next `load_track()` or `play()` call and within 30 seconds is not forwarded"; `MediaBackend.report_track_end`, as above | `test_stop_before_track_start_reports_only_stopped` |
| A `stop()` while paused returns `True` and reports only `STOPPED`. Opt-in. | `MediaBackend.report_track_end`, as above | `test_stop_while_paused_reports_only_stopped` |
| A failed start reports `ERROR` with the uri. A `load_track()` that returns `False` reports nothing. | `MediaBackend.report`, and `PlaybackEvent`: loading "is reported through `load_track`'s return value" | `test_failed_start_error_carries_uri` |
| A failed start reports no `TRACK_START`. Opt-in. | None. The template does not give an order for a failed start. | `test_failed_start_reports_no_track_start` |
| A failed start while another track plays: each `ERROR` names the new or the playing track, one names the new track, and each `END_OF_MEDIA` names the playing track. Opt-in. With `CHECK_FAILED_START_ORDER`, no `TRACK_START` names the new track; the template does not state that part. | `MediaBackend.report`: "Plugins MUST attach the `uri` of the track the event belongs to" | `test_failed_start_while_playing_names_new_track` |
| When `pause()` then `resume()` reports `PAUSED` and `RESUMED`, `PAUSED` comes first. | `PlaybackEvent`: "PAUSED and RESUMED are observation-only and optional" | `test_pause_resume_order` |
| `pause()` then `resume()` reports no `TRACK_START`. Opt-in. | None. The template does not state it. | `test_pause_resume_reports_no_track_start` |
| During a switch to a second track, an `END_OF_MEDIA` or `ERROR` names the first track. | `MediaBackend.report`: the uri lets the daemon "detect and drop a stale event" | `test_switch_end_events_name_first_track` |
| A late end event of an earlier track carries the uri of that track. | `MediaBackend.report`: "a late callback from a previous track's watcher thread" | `test_late_event_carries_earlier_uri` |
| A replay of the same uri reports two `TRACK_START` and two `END_OF_MEDIA`, and no `ERROR` or `STOPPED`. Opt-in. | None. The template does not state it. | `test_replay_reports_each_end` |

The template does not forward the first `TRACK_START` that follows a `stop()` of a play whose start it did not see. It calls `_stop()` again on a daemon thread named `MediaBackend-late-stop`, and the end of that play reports `STOPPED`. A play that reported `TRACK_START` before `stop()` has nothing pending, so a later `TRACK_START` is forwarded. `test_stop_during_track_switch_reports_only_stopped` and `test_stop_before_track_start_reports_only_stopped` can have such a thread. Each one calls `settle_stop()` before it reads the events: `settle()`, a wait for each `MediaBackend-late-stop` thread that started in this test, and `settle()` again. A player can confirm the start on its own thread while the first `settle()` waits, so the thread can start there. The check fails when a thread is still alive after `event_timeout` seconds. It does not wait for a thread that was alive before the test started. The other stop checks call `settle()` only, because a play with a confirmed start has no late start.

A plugin test that has its own stop sequence, with a `stop()` that can come before the `TRACK_START`, calls `self.settle_stop()` in place of `self.settle()` before it reads the events. With `settle()` alone, the test can read the events before the second `_stop()` has reported.

### Not checked

With `CHECK_REPLAY`, the harness counts the start and end events of a replay.
With `CHECK_STOP_WHILE_PAUSED`, it requires that a stop while paused returns `True`.
The harness has no general check for the rules in this list:

- `STOPPED` reported two times after one `stop()`.
- A second end event (`END_OF_MEDIA` or `ERROR`) after a natural end.
- A `stop()` that reports nothing, when `REQUIRE_STOPPED` is off.
- A `_stop()` that returns `False`.
- A `uri` on `TRACK_START`, `STOPPED`, `PAUSED` or `RESUMED`.
- `TRACK_START` once for each track.
- An end event for the first track during a switch: `test_switch_end_events_name_first_track` passes when the backend reports none.
- A report through a `report` method that the backend bound before `setUp()`: the harness does not see it in `self.raw`.
- An event that comes after `settle()` returns, when the driver does not override `settle()`.

## See also

- `MediaBackend`, `PlaybackEvent` (`ovos_plugin_manager.templates.media`)
- The daemon side of the contract: `docs/backend-events.md` in `ovos-media`
- Player-side harness: [media-testing.md](media-testing.md)

---
[← Prev](media-provider-testing.md) · [Home](index.md) · [Next →](media-fakes.md)
