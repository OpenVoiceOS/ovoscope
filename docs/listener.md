# Listener

<!-- agent-hint
covers: ovoscope.listener and ovoscope.wakeword_probe
source: ovoscope/listener.py, ovoscope/wakeword_probe.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: voice-loop.md
-->

`MiniListener` runs audio transformer plugins, VAD engines and wake word engines on bytes that the test gives.
It records the messages that these plugins send. [MiniVoiceLoop](voice-loop.md) runs the whole loop of the listener.

The audio transformer methods need the `listener` extra.

```bash
uv pip install --prerelease=allow "ovoscope[listener]"
```

The VAD and wake word methods do not need it.

## Audio transformers

```python
from ovos_bus_client.message import Message
from ovos_plugin_manager.templates.transformers import AudioTransformer

from ovoscope.listener import get_mini_listener


class Marker(AudioTransformer):
    def __init__(self):
        super().__init__("marker", config={"sample_rate": 16000})

    def on_audio(self, audio_data):
        self.bus.emit(Message("test.audio", {"size": len(audio_data)}))
        return audio_data


listener = get_mini_listener(plugin_instances={"marker": Marker()})
messages = listener.feed_audio(b"\x00" * 1024)
assert any(m.msg_type == "test.audio" for m in messages)
listener.shutdown()
```

`transformer_plugins=["plugin-id"]` loads installed plugins by name in place of `plugin_instances`.

## Audio to utterance

`listen()` runs the transformers on the audio, calls the STT object, and sends `recognizer_loop:utterance` when the text is not empty.

```python
from unittest.mock import MagicMock

stt = MagicMock()
stt.execute.return_value = "turn on the lights"

listener = get_mini_listener()
messages = listener.listen(b"\x00" * 3200, language="en-us", stt_instance=stt)
utterance = next(m for m in messages if m.msg_type == "recognizer_loop:utterance")
assert utterance.data["utterances"] == ["turn on the lights"]
listener.shutdown()
```

The audio is WAV bytes, raw PCM bytes or the path of a WAV file.

## MiniListener

<!-- check: params listener:get_mini_listener -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `transformer_plugins` | `None` | Plugin names to load |
| `config` | `None` | Full configuration. It replaces `transformer_plugins` |
| `plugin_instances` | `None` | `{name: plugin}` objects |
| `stt_instance` | `None` | STT object for `listen()` |
| `vad_plugin` | `None` | VAD plugin to load by name |
| `vad_instance` | `None` | VAD object |
| `ww_plugin` | `None` | Wake word plugin to load for `hey_mycroft` |
| `ww_instances` | `None` | `{name: engine}` objects |
| `modernize` | `True` | A legacy topic also reaches `ovos.*` listeners |
| `emit_legacy` | `True` | An `ovos.*` topic also reaches legacy listeners |

<!-- check: members listener:MiniListener -->

| Method | Effect |
| :--- | :--- |
| `feed_audio(chunk)` | Feed audio that is not speech |
| `feed_speech(chunk)` | Feed speech audio |
| `feed_audio_stream(chunks, feed="feed_audio", chunk_size=2048)` | Feed many frames and keep all messages |
| `transform(chunk)` | Return `(audio, context, messages)` |
| `listen(audio, language="en-us", stt_instance=None, sample_rate=16000, sample_width=2)` | Transformers, then STT |
| `is_silence(chunk)` | Ask the VAD |
| `extract_speech(audio)` | The speech frames from the VAD |
| `detect_wakeword(chunk, ww_name=None)` | Feed one frame to the engines |
| `scan_for_wakeword(audio, frame_size=2048, ww_name=None)` | Return `(found, frame index)` |
| `shutdown()` | Stop the plugins and engines |

`feed_audio`, `feed_speech` and `listen` each remove the earlier messages first. A decoder that needs many frames
needs `feed_audio_stream`.

## Mock engines

`MockVADEngine` calls a chunk silence when all its bytes are zero.
`MockHotWordEngine(key_phrase="hey_mycroft", trigger_after=1)` detects after `trigger_after` frames.

```python
from ovoscope.listener import MockHotWordEngine, MockVADEngine, VADTest, WakeWordTest

VADTest(vad_instance=MockVADEngine(), audio_input=b"\x01" * 512,
        expect_silence=False).execute()

WakeWordTest(ww_instances={"hey_mycroft": MockHotWordEngine(trigger_after=2)},
             expected_detection_frame=1).execute()
```

## Declarative tests

<!-- check: params listener:ListenerTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `plugin_instances` | `{}` | Plugin objects |
| `transformer_plugins` | `[]` | Plugin names |
| `config` | `{}` | Full configuration |
| `audio_input` | `b"\x00" * 1024` | The audio |
| `feed_method` | `"feed_audio"` | The method of `MiniListener` to call |
| `chunk_size` | `2048` | Frame size for `feed_audio_stream` |
| `expected_types` | `[]` | Types that must appear |
| `forbidden_types` | `[]` | Types that must not appear |
| `stt_instance` | `None` | STT object |

<!-- check: params listener:VADTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `audio_input` | `b"\x00" * 1024` | The audio |
| `vad_plugin` | `None` | VAD plugin name |
| `vad_instance` | `None` | VAD object |
| `expect_silence` | `None` | The expected result of `is_silence` |
| `expect_speech_bytes` | `None` | The expected result of `extract_speech` |

<!-- check: params listener:WakeWordTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `audio_chunks` | `[b"\x00" * 512] * 5` | The frames |
| `ww_plugin` | `None` | Wake word plugin name |
| `ww_instances` | `None` | Engine objects |
| `key_phrase` | `"hey_mycroft"` | Not used. `ww_plugin` loads `hey_mycroft` |
| `expect_detected` | `True` | The expected result |
| `expected_detection_frame` | `None` | The expected frame index |

`VADTest` and `WakeWordTest` need an engine object or a plugin name, else they raise `RuntimeError`.

## Wake word probe

`ovoscope.wakeword_probe` streams one audio clip into a real wake word engine, with silence before and after it.
It needs the `bench` extra, which adds `numpy`, and the plugin of the engine.

```python
import numpy as np

from ovoscope.wakeword_probe import WakeWordProbe

probe = WakeWordProbe.from_plugin("my-wakeword-plugin", key_phrase="hey_mycroft")
result = probe.detect(np.zeros(16000, dtype="float32"))
print(result.detected, result.latency_ms, result.frames_to_detection)
```

The clip is mono `float32` in the range -1 to 1, at 16 kHz.

---

[← Prev](phal.md) · [Home](index.md) · [Next →](voice-loop.md)
