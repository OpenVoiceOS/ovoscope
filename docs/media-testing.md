# Media player

<!-- agent-hint
covers: ovoscope.media, the harness for the player of ovos-media
source: ovoscope/media.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: media-backend-conformance.md, media-provider-testing.md
-->

`ovoscope.media` runs the player of `ovos-media`, `OCPMediaPlayer`, on a `FakeBus`.
No audio plays.

By default, `AudioService` is a mock, so the player does not call the `MockOCPBackend` in `harness.backend`.
The harness uses that object only to send the end and the error of a track.
The `assert_backend_*` methods and `played_uris` do not show what the player did.
Use `assert_player_state` and `assert_now_playing_uri`, or use [a real backend](#real-backend).

```bash
uv pip install --prerelease=allow 'ovoscope[media]'
```

## Play a track

```python
from ovos_utils.ocp import MediaEntry, PlaybackType, PlayerState

from ovoscope.media import OCPPlayerHarness

with OCPPlayerHarness() as harness:
    entry = MediaEntry(uri="http://example.com/song.mp3", playback=PlaybackType.AUDIO)
    harness.play(entry)
    harness.assert_player_state(PlayerState.PLAYING)

    harness.pause()
    harness.assert_player_state(PlayerState.PAUSED)

    harness.resume()
    harness.stop()
    harness.assert_player_state(PlayerState.STOPPED)
```

The harness replaces `AudioService`, `VideoService`, `WebService`, `OcpMprisExporter`,
`OCPMediaCatalog` and `Configuration` of `ovos_media.player`. So no D-Bus session is necessary.

<!-- check: params media:OCPPlayerHarness -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `backend_namespace` | `audio` | Namespace of the backend |
| `backend_factory` | `None` | A function `bus -> backend` that returns a real backend |
| `modernize` | `True` | A legacy topic also reaches `ovos.*` listeners |
| `emit_legacy` | `True` | An `ovos.*` topic also reaches legacy listeners |

## Control methods

`play` waits until the player is idle. The other methods wait 50 ms.

<!-- check: members media:OCPPlayerHarness -->

| Method | Message sent |
| :--- | :--- |
| `play(track, timeout=10.0)` | `ovos.common_play.play`. No listener raises `RuntimeError`. No settle raises `TimeoutError` |
| `pause()` | `ovos.common_play.pause` |
| `resume()` | `ovos.common_play.resume` |
| `stop()` | `ovos.common_play.stop` |
| `next_track()` | `ovos.common_play.next` |
| `prev_track()` | `ovos.common_play.previous` |
| `duck()` | `ovos.audio.output.started` |
| `unduck()` | `ovos.audio.output.ended` |
| `cork()` | `ovos.common_play.cork` |
| `uncork()` | `ovos.common_play.uncork` |
| `simulate_track_end()` | The backend reports the end of the media |
| `simulate_invalid_stream()` | The backend reports an invalid stream |

## Assertions

Each assertion waits up to `settle_timeout` seconds, 2.0 by default.

<!-- check: members media:OCPPlayerHarness -->

| Method | Requirement |
| :--- | :--- |
| `assert_player_state(state)` | `player.state` is `state` |
| `assert_media_state(state)` | `player.media_state` is `state` |
| `assert_backend_playing()` | `harness.backend.is_playing` is true |
| `assert_backend_paused()` | `harness.backend.is_paused` is true |
| `assert_backend_stopped()` | Both values are false |
| `assert_now_playing_uri(uri)` | `now_playing.uri` is `uri` |

The harness also has the attributes `player`, `bus`, `backend` and `gui`. `gui` is a `MagicMock`.

## Queue

```python
from ovos_bus_client.message import Message

harness.bus.emit(Message("ovos.common_play.play", {
    "media": first.as_dict,
    "playlist": [first.as_dict, second.as_dict],
}))
harness.player.dispatcher.settle()
harness.assert_now_playing_uri(first.uri)
harness.next_track()
harness.assert_now_playing_uri(second.uri)
```

The player runs its commands on its own threads.
After a direct `bus.emit`, wait with `harness.player.dispatcher.settle()`.

## Duck and cork

`ovos-media` has two ways to make room for the voice assistant.

| Way | Trigger | Effect on a playing player |
| :--- | :--- | :--- |
| Duck | The assistant speaks | The volume goes down. The player stays `PLAYING` |
| Cork | The microphone opens | The player pauses |

`uncork` resumes only a player that the cork paused. A pause by the user stays.

```python
with OCPPlayerHarness() as harness:
    harness.play(entry)
    harness.cork()
    harness.assert_player_state(PlayerState.PAUSED)
    harness.uncork()
    harness.assert_player_state(PlayerState.PLAYING)
```

After `recognizer_loop:record_end`, a corked player waits up to 8 seconds for a `speak` message.
It uncorks when no such message arrives. `ovos.utterance.handled` also uncorks it.
Patch `wait_for_message` to skip the wait.

```python
from unittest.mock import patch

with OCPPlayerHarness() as harness:
    harness.play(entry)
    harness.cork()
    with patch.object(harness.bus, "wait_for_message", return_value=None):
        harness.bus.emit(Message("recognizer_loop:record_end"))
    harness.assert_player_state(PlayerState.PLAYING)
```

## Real backend

With `backend_factory`, the harness runs a real `AudioService` with your backend as its only service.
The player then calls your backend. Mock the network client of the backend in the factory.

```python
def make_backend(bus):
    backend = MyBackend(config={}, bus=bus)
    backend.api = mock_client
    return backend


with OCPPlayerHarness(backend_factory=make_backend) as harness:
    harness.play(MediaEntry(uri="library://track/42", playback=PlaybackType.AUDIO))
```

The harness loads no stream extractor, so it skips the stream check of the player.
The `assert_backend_*` methods read `is_playing` and `is_paused` of your backend.
A real backend does not always have these fields, so check its own state directly.

## OCPCaptureSession

`OCPCaptureSession(bus, track_prefixes=...)` records the media messages.

```python
from ovoscope.media import OCPCaptureSession

with OCPPlayerHarness() as harness:
    with OCPCaptureSession(harness.bus) as session:
        harness.play(entry)
    session.assert_sequence("ovos.common_play.player.state")
```

The default prefixes are `ovos.common_play.`, `ovos.audio.`, `recognizer_loop:audio_output`,
`ovos.listener.record` and `recognizer_loop:record`.

## MockOCPBackend

<!-- check: members media:MockOCPBackend -->

| Member | Value |
| :--- | :--- |
| `played_uris` | All URIs that the backend received |
| `is_playing` | `True` after `play()` |
| `is_paused` | `True` after `pause()` |
| `current_uri` | The last loaded URI |
| `namespace` | `audio` by default |
| `simulate_end()` | Report the end of the media |
| `simulate_invalid_stream()` | Report an invalid stream |
| `reset()` | Clear the records |

---

[← Prev](audio-testing.md) · [Home](index.md) · [Next →](media-provider-testing.md)
