# Typed messages

<!-- agent-hint
covers: ovoscope.pydantic_helpers, typed bus messages and fixture validation
source: ovoscope/pydantic_helpers.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: end2end-test.md
-->

`ovoscope.pydantic_helpers` connects the bus messages of a test with the models of `ovos-pydantic-models`.
A model checks its fields when you make it, so a missing required field or a wrong type fails early.
An unknown field name does not raise an error.

```bash
uv pip install --prerelease=allow 'ovoscope[pydantic]'
```

## Build a source message

```python
from ovos_pydantic_models import RecognizerLoopUtteranceData, RecognizerLoopUtteranceMessage

from ovoscope.pydantic_helpers import to_bus_message

utterance = to_bus_message(RecognizerLoopUtteranceMessage(
    data=RecognizerLoopUtteranceData(utterances=["hello world"], lang="en-US")))
```

The result is an `ovos_bus_client` `Message`, so `End2EndTest` accepts it.

## Check a recorded message

```python
from ovos_pydantic_models import SpeakMessage

from ovoscope.pydantic_helpers import from_bus_message

for message in messages:
    if message.msg_type in ("speak", "ovos.utterance.speak"):
        speak = from_bus_message(message, SpeakMessage)
        assert speak.data.utterance
```

`from_bus_message` raises `pydantic.ValidationError` when the message does not match the model.

## Check a fixture file

```python
from ovoscope import End2EndTest
from ovoscope.pydantic_helpers import validate_fixture

test = End2EndTest.deserialize(validate_fixture("test/fixtures/hello.json"))
```

`validate_fixture` checks each source message and expected message against `OpenVoiceOSMessage`.
A bad message raises `ValueError` with the section and the index.
The [`ovoscope validate`](cli.md#ovoscope-validate) command uses it when the extra is installed.

## Functions

| Function | Effect |
| :--- | :--- |
| `to_bus_message(model)` | Convert a model to a `Message` |
| `from_bus_message(message, model)` | Convert a `Message` to a model |
| `validate_fixture(path)` | Load a fixture file and check its messages |

Without the extra, these functions raise `ImportError`.

---

[← Prev](multi-engine-golden.md) · [Home](index.md) · [Next →](audio-testing.md)
