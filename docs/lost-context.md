# Lost context
<!-- agent-hint: verify with `pytest test/unittests/test_doc_examples.py -k lost-context` -->

`lost_context` finds the messages that do not go back to the device that asked.

```python
import pytest
from ovos_bus_client.message import Message
from ovos_workshop.decorators import intent_handler
from ovos_workshop.intents import IntentBuilder
from ovos_workshop.skills.ovos import OVOSSkill

from ovoscope import get_minicroft, lost_context, satellite_utterance

SKILL_ID = "zebra-skill.example"


class ZebraSkill(OVOSSkill):
    def initialize(self):
        self.register_vocabulary("zebra", "Zebra")
        self.register_vocabulary("walrus", "Walrus")

    @intent_handler(IntentBuilder("ZebraIntent").require("Zebra"))
    def handle_zebra(self, message):
        self.speak("it has stripes")

    @intent_handler(IntentBuilder("WalrusIntent").require("Walrus"))
    def handle_walrus(self, message):
        self.bus.emit(Message("zebra-skill.example.found"))  # wrong: a new context


@pytest.fixture(scope="module")
def croft():
    croft = get_minicroft([SKILL_ID], extra_skills={SKILL_ID: ZebraSkill})
    yield croft
    croft.stop()


def test_a_correct_handler(croft):
    assert lost_context(croft, SKILL_ID, "zebra") == []


def test_a_handler_that_loses_the_context(croft):
    assert lost_context(croft, SKILL_ID, "walrus") == ["zebra-skill.example.found"]
```

For an installed skill, call `get_minicroft(["<skill id>"])` and write one test for each intent, with `== []`.

## The fault

Each message has a `context`. It holds the session and two addresses, `source` and `destination`. `message.forward` and `message.reply` keep the session. `forward` keeps both addresses, and `reply` swaps them. The name of the device that asked is then in one of the two. `self.speak` does the same.

`Message("some.topic")` in a handler starts with an empty context. The message then belongs to the default session and names no device. A device that is not the local one, for example a satellite, does not get it.

The correction is in the skill:

```text
self.bus.emit(message.forward("zebra-skill.example.found"))
```

A test in the default session with no `source` passes with this fault, because it has nothing to lose. `lost_context` sends the utterance with a session of its own and the source `sat-7`.

## `lost_context(minicroft, skill_id, utterance, lang="en-US", timeout=20)`

Sends one utterance, waits for `ovos.utterance.handled`, and returns the types of the messages that lost the context, in order.

| Argument | Description |
| :--- | :--- |
| `minicroft` | A running `MiniCroft` with the skill loaded |
| `skill_id` | The skill that must handle the utterance, also for a fallback or a common query answer. Give the id of a pipeline plugin when the plugin handles the utterance itself |
| `utterance` | The text, or a `Message` that has a `source` and a named session |
| `lang` | The language of the text. Not used for a `Message` |
| `timeout` | Seconds to wait for the end of the utterance |

A message that is made from a lost message is lost too, so correct the first one in the list first.

It raises an error when an empty list would not show that the skill is correct:

| Error | Cause |
| :--- | :--- |
| `AssertionError: <skill_id> did not handle the utterance` | The skill is not loaded, another skill matched, or the intent handler raised. The error lists the messages. |
| `AssertionError: the utterance did not end within <timeout> s, or another one ended first` | `ovos.utterance.handled` did not arrive, or the handler sent another utterance and that one ended first |
| `ValueError` | The `Message` has no `source`, or its session is the default one |

## Limits

- A message that the skill sends after the end of the utterance, for example from a timer, is not in this list. It can be in the list of the next call, although it kept its context. Use another `MiniCroft` for that test.
- The check compares the `session_id`. It does not find a session that keeps its id and loses another field.
- The topics in `DEFAULT_IGNORED` and the end of the speech are not checked, because `MiniCroft` sends them itself.

## `satellite_utterance(utterance, lang="en-US", **session_fields)`

Returns the `Message` that `lost_context` sends for a text. The other arguments go to `Session`:

```python
def test_with_one_engine(croft):
    message = satellite_utterance("zebra", pipeline=["ovos-adapt-pipeline-plugin-high"])
    assert lost_context(croft, SKILL_ID, message) == []
```

It is also a source message for [`CaptureSession`](capture-session.md) and [`End2EndTest`](end2end-test.md).

---
[← Capture Session](capture-session.md) · [Home](index.md) · [End2EndTest →](end2end-test.md)
