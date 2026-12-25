# Audio, speech and playback

<!-- agent-hint
covers: ovoscope.audio harnesses for ovos-audio, and the TTS intelligibility harness
source: ovoscope/audio.py, ovoscope/tts_intelligibility.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: listener.md, media-testing.md
-->

`ovoscope.audio` runs the services of `ovos-audio` on a `FakeBus`, with a mock backend and a mock TTS.
No sound plays.

```bash
uv pip install --prerelease=allow 'ovoscope[audio]'
```

| Harness | Runs |
| :--- | :--- |
| `AudioServiceHarness` | `AudioService`: backends, volume ducking, the stop guard |
| `PlaybackServiceHarness` | `PlaybackService`: TTS, the playback events, the listen trigger |
| `AudioCaptureSession` | A recorder for audio messages |

## Audio service

```python
from ovos_bus_client.message import Message

from ovoscope.audio import AudioServiceHarness

with AudioServiceHarness() as harness:
    harness.play(["http://example.com/track.mp3"])
    harness.assert_playing()
    harness.bus.emit(Message("recognizer_loop:audio_output_start"))
    harness.assert_volume_lowered()
```

<!-- check: params audio:AudioServiceHarness -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `backend_name` | `mock` | Name of the mock backend |
| `validate_source` | `False` | Check the session source |
| `disable_ocp` | `True` | Passed to `AudioService`. The harness loads no plugin, so the value has no effect |
| `modernize` | `True` | A legacy topic also reaches `ovos.*` listeners |
| `emit_legacy` | `True` | An `ovos.*` topic also reaches legacy listeners |

<!-- check: members audio:AudioServiceHarness -->

| Method | Effect |
| :--- | :--- |
| `play(tracks, backend=None, repeat=False)` | Send the play message |
| `pause()`, `resume()`, `stop()` | Send the message |
| `queue(tracks)` | Add tracks. Before a play, or after a stop, play them |
| `get_track_info()` | Return the data of the track reply |
| `list_backends()` | Return the data of the backend reply |
| `assert_playing()` | The backend plays |
| `assert_paused()` | The backend is paused |
| `assert_stopped()` | The backend does not play and is not paused |
| `assert_volume_lowered()` | `lower_volume()` ran |
| `assert_volume_restored()` | `restore_volume()` ran |

`AudioService` ignores a stop in the first second after play. Wait more than one second before `stop()`.

```python
import time

from ovoscope.audio import AudioServiceHarness

with AudioServiceHarness() as harness:
    harness.play(["http://example.com/song.mp3"])
    time.sleep(1.1)
    harness.stop()
    harness.assert_stopped()
```

`MockAudioBackend` records the calls.

<!-- check: members audio:MockAudioBackend -->

| Attribute | Value |
| :--- | :--- |
| `played_tracks` | The URIs of the last play message, and the URIs that `queue()` added after it |
| `is_playing` | `True` after `play()` |
| `is_paused` | `True` after `pause()` |
| `current_track` | The first URI of the last list |
| `lower_volume_calls` | Number of `lower_volume()` calls |
| `restore_volume_calls` | Number of `restore_volume()` calls |
| `reset()` | Clear the records |

## Playback service

```python
from ovoscope.audio import PlaybackServiceHarness

with PlaybackServiceHarness() as harness:
    harness.speak("hello world")
    harness.assert_spoke("hello world")
    harness.assert_audio_output_ended()
```

<!-- check: params audio:PlaybackServiceHarness -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `validate_source` | `False` | Check the session source |
| `disable_ocp` | `True` | Do not load the OCP plugin |
| `tts` | `None` | A TTS instance. With `None`, `MockTTS` |
| `modernize` | `True` | A legacy topic also reaches `ovos.*` listeners |
| `emit_legacy` | `True` | An `ovos.*` topic also reaches legacy listeners |

<!-- check: members audio:PlaybackServiceHarness -->

| Member | Effect |
| :--- | :--- |
| `speak(utterance, expect_response=False, timeout=10.0)` | Send `ovos.utterance.speak` and wait for the end of playback |
| `stop()` | Send `mycroft.stop` |
| `assert_spoke(text)` | `MockTTS` synthesised the text |
| `assert_audio_output_started(timeout=3.0)` | `ovos.audio.output.started` arrived |
| `assert_audio_output_ended(timeout=3.0)` | `ovos.audio.output.ended` arrived |
| `assert_mic_listen(timeout=3.0)` | `ovos.mic.listen` arrived |
| `captured_wavs` | The files that playback received |

The harness replaces `play_audio` of `ovos_audio.playback` with a stub.
The TTS queue is process-wide, so only one `PlaybackServiceHarness` can be active. A second one raises `RuntimeError`.

`MockTTS` writes a silent WAV file and records each sentence in `spoken_utterances`.

## AudioCaptureSession

`AudioCaptureSession(bus)` records the messages whose type starts with one of these prefixes:
`mycroft.audio.`, `ovos.audio.output`, `recognizer_loop:audio_output`, `ovos.mic.listen` and `mycroft.mic.listen`.
Use it as a context manager, then read `messages` and `message_types`.
`assert_sequence(*types)` requires the types in this order, and other types can come between them.

## Reply messages

Subscribe to the reply before you send the request.

```python
import threading

from ovos_bus_client.message import Message

from ovoscope.audio import AudioServiceHarness

done = threading.Event()

with AudioServiceHarness() as harness:
    harness.bus.on("mycroft.audio.service.track_info_reply", lambda m: done.set())
    harness.bus.emit(Message("mycroft.audio.service.track_info"))
    assert done.wait(timeout=2)
```

## TTS intelligibility

`ovoscope.tts_intelligibility` sends sentences to a TTS plugin and transcribes the audio with a reference STT.
It reports the word error rate and the character error rate.

```bash
uv pip install --prerelease=allow 'ovoscope[tts]'
```

```python
from ovoscope.tts_intelligibility import TTSIntelligibilityHarness

with TTSIntelligibilityHarness(tts, lang="en-US") as harness:
    report = harness.score(["hello world", "what time is it"])

print(report.mean_wer, report.mean_cer)
```

`tts` is the instance of the plugin under test.

<!-- check: params tts_intelligibility:TTSIntelligibilityHarness -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `tts` | required | The TTS plugin instance |
| `lang` | `en-US` | Language of transcription and scoring. In `direct` mode, also of synthesis. `playback` mode sends `en-US` |
| `voice` | `None` | Voice id for `get_tts` in `direct` mode. `playback` mode only writes it in the report |
| `reference_stt` | `None` | The STT that transcribes. With `None`, faster-whisper `tiny` |
| `mode` | `playback` | `playback` runs `PlaybackService`. `direct` calls `get_tts` only |
| `speak_timeout` | `30.0` | Seconds for each sentence in `playback` mode |

`score_one(utterance)` returns one `UtteranceScore`, and `score(utterances)` returns an `IntelligibilityReport`.
`score_tts_intelligibility(tts, utterances, ...)` does both steps of the example in one call.
When `UtteranceScore.transcribe_failed` is `True`, the reference STT failed, and the error rates say nothing about the TTS.
`IntelligibilityReport` also has `to_dict()` and `to_markdown_row()`.

---

[← Prev](pydantic-integration.md) · [Home](index.md) · [Next →](media-testing.md)
