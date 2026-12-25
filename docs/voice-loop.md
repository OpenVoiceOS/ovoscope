# Voice loop

<!-- agent-hint
covers: ovoscope.voice_loop, simple_listener and classic_listener
source: ovoscope/voice_loop.py, ovoscope/simple_listener.py, ovoscope/classic_listener.py
generated: no
verify: python3 docs/check_examples.py
see: listener.md
-->

These harnesses run a listener service on a `FakeBus` and record the `recognizer_loop:*` messages.
The test gives the audio, and mock objects replace the microphone, VAD, STT and wake word engine.

| Listener | Harness | Package to install |
| :--- | :--- | :--- |
| ovos-dinkum-listener | `MiniVoiceLoop` | the `listener` extra |
| ovos-simple-listener | `MiniSimpleListener` | `ovos-simple-listener` |
| mycroft-classic-listener | `MiniClassicListener` | `mycroft-classic-listener` |

## Wake word and verifiers

`feed_chunks` sends PCM frames to the wake word stage of `DinkumVoiceLoop` only.

```python
from unittest.mock import Mock

from ovoscope.voice_loop import MiniVoiceLoop, MockHotWordEngine

frames = [b"\x00" * 512] * 5


def loop(verifier):
    engine = MockHotWordEngine("hey_mycroft", trigger_after=3)
    return MiniVoiceLoop(ww_instances={"hey_mycroft": engine}, verifiers=[verifier])


accept = Mock()
accept.verify.return_value = True
with loop(accept) as voice_loop:
    voice_loop.assert_wakeword_detected(voice_loop.feed_chunks(frames))

reject = Mock()
reject.verify.return_value = False
with loop(reject) as voice_loop:
    voice_loop.assert_wakeword_suppressed(voice_loop.feed_chunks(frames))
```

Only a verifier that returns a false value stops the detection. The harness skips a verifier that raises.
The verifier check needs an `ovos-dinkum-listener` release that has `HotwordContainer.verify`.

## The whole loop

`feed_file` runs `DinkumVoiceLoop.run()` over audio, with silent frames at the end.

```python
from ovoscope.voice_loop import MiniVoiceLoop, MockStreamingSTT

stt = MockStreamingSTT(transcript="what time is it")
with MiniVoiceLoop(stt_instance=stt) as voice_loop:
    messages = voice_loop.feed_file("command.wav")
    voice_loop.assert_utterance_emitted("what time is it", messages)
```

The audio is the path of a WAV file, WAV bytes or raw PCM bytes.

`VoiceLoopTest` holds one test as data.

<!-- check: params voice_loop:VoiceLoopTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `ww_instances` | `None` | `{name: engine}`. The default is one `MockHotWordEngine` |
| `verifiers` | `None` | Objects with `verify(audio)` |
| `vad_instance` | `None` | The default is `MockVADEngine` |
| `stt_instance` | `None` | The default is `MockStreamingSTT` |
| `audio_chunks` | `[b"\x00" * 512] * 5` | Frames for `feed_chunks` |
| `audio_file` | `None` | When set, the test uses `feed_file` |
| `expect_record_begin` | `True` | `False` requires no wake word event |
| `expect_utterance` | `None` | Text that the utterance must contain |

## Shared assertions

The three harnesses have these methods. Each takes an optional message list, and the default is the last result.

<!-- check: members voice_loop:ListenerHarness -->

| Method | Requirement |
| :--- | :--- |
| `assert_record_begin_emitted()` | `recognizer_loop:record_begin` exists |
| `assert_wakeword_detected()` | `recognizer_loop:wakeword` and `record_begin` exist |
| `assert_wakeword_suppressed()` | Neither of them exists |
| `assert_utterance_emitted(utterance=None)` | `recognizer_loop:utterance` exists, with this text when given |

## ovos-simple-listener

```python
from ovoscope.simple_listener import MiniSimpleListener
from ovoscope.voice_loop import MockHotWordEngine, MockStreamingSTT

with MiniSimpleListener(
    wakeword=MockHotWordEngine("hey_mycroft", trigger_after=2),
    stt_instance=MockStreamingSTT(transcript="turn on the lights"),
) as listener:
    messages = listener.feed_file("command.wav")
    listener.assert_utterance_emitted("turn on the lights", messages)
```

The defaults are `min_speech_seconds=0.0` and `max_silence_seconds=0.1`, so a command ends fast.

## mycroft-classic-listener

`bridge_recognizer_loop_to_bus(loop, bus)` sends the wake word, record, utterance and awoken events of a
`RecognizerLoop` to a bus. It sends a failed transcription as `recognizer_loop:speech.recognition.unknown`,
but the service sends `mycroft.speech.recognition.unknown`.
It does not send the `speak` and `no_internet` events of the loop.

`MiniClassicListener` runs a `RecognizerLoop` on a file. The classic recognizer uses the audio energy,
so check that events exist and not how many there are. `classic_listener_available()` tells a test to skip.

```python
from ovoscope.classic_listener import MiniClassicListener
from ovoscope.voice_loop import MockHotWordEngine, MockStreamingSTT

with MiniClassicListener(
    wakeword=MockHotWordEngine("hey_mycroft", trigger_after=1),
    stt_instance=MockStreamingSTT(transcript="hello world"),
) as listener:
    messages = listener.feed_file("command.wav", tail_silence_seconds=3.0)
    listener.assert_record_begin_emitted(messages)
```

---

[← Prev](listener.md) · [Home](index.md) · [Next →](gui-testing.md)
