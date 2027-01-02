# CaptureSession

<!-- agent-hint
covers: how CaptureSession records bus messages and when a capture ends
source: ovoscope/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: end2end-test.md
-->

`CaptureSession` records the messages of one `MiniCroft` while a test runs.
[`End2EndTest`](end2end-test.md) uses it. Use it directly when a test needs only the messages.

```python
from ovos_bus_client.message import Message
from ovoscope import CaptureSession, get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"])
utterance = Message("recognizer_loop:utterance", {"utterances": ["hello"], "lang": "en-US"})

capture = CaptureSession(minicroft)
completed = capture.capture(utterance, timeout=15)
for message in capture.finish():
    print(message.msg_type, message.data)
minicroft.stop()
```

## Fields

<!-- check: params ovoscope:CaptureSession -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `minicroft` | required | The instance to record |
| `responses` | `[]` | The recorded messages in order |
| `async_responses` | `[]` | The messages whose type is in `async_messages` |
| `eof_msgs` | `DEFAULT_EOF` | Types that end a capture: `ovos.utterance.handled` |
| `eof_count` | `1` | Number of end messages to wait for |
| `terminal_signals` | `True` | Also end on `ovos.utterance.handled` |
| `ignore_messages` | `DEFAULT_IGNORED` | Types to discard. Each name is exact |
| `async_messages` | `[]` | Types to record apart, with no order |
| `done` | `threading.Event()` | Set when the last end message arrives, or by `finish()`. A timeout does not set it |
| `timed_out` | `False` | `True` after a capture that timed out |
| `timeout_seconds` | `None` | The timeout of that capture |

## Methods

<!-- check: members ovoscope:CaptureSession -->

| Method | Effect |
| :--- | :--- |
| `capture(source_message, timeout=20)` | Send the message and wait for the end. Return `True`, or `False` on a timeout |
| `finish()` | Stop recording and return a copy of `responses`. A second call is safe |

The instance subscribes to the bus when you make it. After `finish()`, it records nothing more.

## Message routing

```text
incoming message
  type in async_messages   -->  async_responses
  type in ignore_messages  -->  discarded
  all other types          -->  responses
```

## End of a capture

A capture ends when an `eof_msgs` topic arrives `eof_count` times, or when the timeout ends.
Each utterance ends with `ovos.utterance.handled`, on a match and on a failure.
With `terminal_signals=True`, the capture also ends on that topic, so a narrow `eof_msgs` list does not wait for the full timeout.
This does not apply when `eof_count` is more than 1.

## Ignored messages

`DEFAULT_IGNORED` holds `ovos.skills.settings_changed` and `mycroft.skills.trained`.
`End2EndTest` also ignores the `GUI_IGNORED` topics unless `ignore_gui` is `False`.
The GUI topics are `gui.clear.namespace`, `gui.value.set`, `mycroft.gui.screen.close` and `gui.page.show`.

To discard a topic under its legacy name and its `ovos.*` name, use `both_spellings`.

```python
from ovoscope import CaptureSession, both_spellings

capture = CaptureSession(minicroft, ignore_messages=both_spellings(["speak"]))
```

## Two turns in one capture

`CaptureSession` does not copy the session from one turn to the next. Do it in the test.

```python
capture = CaptureSession(minicroft)
capture.capture(first_utterance, timeout=15)
second_utterance.context["session"] = capture.responses[-1].context["session"]
capture.capture(second_utterance, timeout=15)
messages = capture.finish()
```

`End2EndTest` does this for a list of source messages that have no session.

---

[← Prev](minicroft.md) · [Home](index.md) · [Next →](end2end-test.md)
