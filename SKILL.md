---
name: ovoscope
description: Write and run end-to-end tests for OpenVoiceOS skills with ovoscope. Use when testing OVOS skills, checking which messages a skill sends, or debugging a failing ovoscope test.
trigger: Testing OVOS skills, creating end-to-end tests, scaffolding test files, recording test fixtures
---

# ovoscope: end-to-end tests for OVOS

`ovoscope` runs the real intent pipeline and real skills in one process, on a `FakeBus`. It needs no audio, no network and no running OVOS. A test sends an utterance and checks the messages that come back.

## Install and run

```bash
pip install ovoscope
pytest test/end2end/ -v
```

Put the tests of a skill in `test/end2end/`.

## A test file

The Python blocks on this page form one test file, in this order. It runs as it is, because it brings its own skill.

```python
import pytest
from ovos_bus_client.message import Message
from ovos_spec_tools import SpecMessage
from ovos_workshop.decorators import intent_handler
from ovos_workshop.intents import IntentBuilder
from ovos_workshop.skills.ovos import OVOSSkill

from ovoscope import (DEFAULT_IGNORED, CaptureSession, End2EndTest, both_spellings,
                      get_minicroft, lost_context, satellite_utterance)

SKILL_ID = "zebra-skill.example"


class ZebraSkill(OVOSSkill):
    def initialize(self):
        self.register_vocabulary("zebra", "Zebra")

    @intent_handler(IntentBuilder("ZebraIntent").require("Zebra"))
    def handle_zebra(self, message):
        self.speak("it has stripes")


@pytest.fixture(scope="module")
def croft():
    croft = get_minicroft([SKILL_ID], extra_skills={SKILL_ID: ZebraSkill})
    yield croft
    croft.stop()
```

For a skill that is installed as a plugin, remove the class and call `get_minicroft([SKILL_ID])`. The id is the name of the entry point, for example `ovos-skill-hello-world.openvoiceos`. An id that is not installed gives no error: the skill is not loaded, and nothing handles the utterance.

A `MiniCroft` changes global state of the process, so always call `stop()`.

### 1. The answer reaches the device that asked

Write this test for each intent. It does not check the text of the answer: the third test does.

```python
def test_no_message_loses_its_context(croft):
    assert lost_context(croft, SKILL_ID, "zebra") == []
```

`lost_context` sends the utterance as a satellite does. It returns the type of each message that lost the session or the address. It fails when the skill did not handle the utterance. See `docs/lost-context.md`.

### 2. Learn the sequence of messages

```python
def test_print_the_sequence(croft):
    capture = CaptureSession(croft)
    capture.capture(satellite_utterance("zebra"), timeout=20)
    messages = capture.finish()
    assert not capture.timed_out
    for message in messages:
        print(message.msg_type, message.data)
```

Run it with `pytest -s`, write the expected list by hand, then delete this test.

### 3. The exact messages

```python
def test_answer(croft):
    message = satellite_utterance("zebra")
    End2EndTest(
        minicroft=croft,
        skill_ids=[SKILL_ID],
        source_message=message,
        entry_points=[SpecMessage.UTTERANCE],
        ignore_messages=DEFAULT_IGNORED + both_spellings([SpecMessage.AUDIO_OUTPUT_ENDED]),
        expected_messages=[
            message,
            Message(f"{SKILL_ID}.activate"),
            Message(SpecMessage.INTENT_MATCHED),
            Message(SpecMessage.INTENT_HANDLER_START),
            Message(f"{SKILL_ID}:ZebraIntent"),
            Message("mycroft.skill.handler.start"),
            Message(SpecMessage.SPEAK, {"utterance": "it has stripes"}),
            Message("recognizer_loop:audio_output_start"),
            Message("mycroft.skill.handler.complete"),
            Message(SpecMessage.INTENT_HANDLER_COMPLETE),
            Message(SpecMessage.UTTERANCE_HANDLED),
        ],
    ).execute(timeout=20)
```

- `expected_messages` is a list of `Message` objects, in order. Only the keys that you give in `data` and `context` are compared. `source` and `destination` are always checked.
- The topic of an intent is `<skill_id>:<name in IntentBuilder>`. The other lines are the same for each keyword intent that speaks one time.
- Use a `SpecMessage` member for each topic that has one. For the other topics, copy the name that the capture shows.
- `entry_points` names the topic of the source message. All later messages are answers, so the test expects their `source` and `destination` swapped.
- `MiniCroft` sends the end of the speech 0.1 s after each answer, so it can arrive in the next test. The list in `ignore_messages` removes it. `both_spellings` gives the `ovos.*` name and the legacy name of a topic.
- `execute()` raises `AssertionError` on the first difference.

## Calls that do not exist

| Wrong | Right |
| :--- | :--- |
| `End2EndTest(utterance=..., skill_id=...)` | `End2EndTest(skill_ids=[...], source_message=Message(...), expected_messages=[...])` |
| `expected_messages=["speak"]` | `expected_messages=[Message("ovos.utterance.speak")]` |
| `test.execute(minicroft)` | `End2EndTest(minicroft=minicroft, ...).execute(timeout=20)` |
| `with CaptureSession(minicroft) as session:` | `capture = CaptureSession(minicroft)`, then `capture.capture(message)` and `capture.finish()` |
| `ovoscope record <skill_id> "<text>"` | `ovoscope record --skill-id <skill_id> --utterance "<text>" --output <file>` |

`End2EndTest` has an argument `skill_id`. It does not load a skill. It keeps only the messages of that skill, and switches the check of `source` and `destination` off.

## Pipeline

The default pipeline has stop, converse, Adapt, Padatious, Padacioso and fallback. Common query, persona, OCP and m2v are not in it. Add them with `extra_pipelines`, for example `get_minicroft([...], extra_pipelines=ovoscope.COMMON_QUERY_PIPELINE)`. A plugin that is not in the pipeline never matches.

## Command line

```bash
# save the messages of one utterance
ovoscope record --skill-id ovos-skill-hello-world.openvoiceos \
    --utterance "hello world" --output hello.json
# check the format of a file
ovoscope validate hello.json
# compare two files
ovoscope diff expected.json hello.json
```

A recording holds values of its own run, for example the `utterance_id`. A test from it compares them too, and fails ([issue 279](https://github.com/OpenVoiceOS/ovoscope/issues/279)). Use a recording to read the sequence, not as a test.

## Bus coverage

```bash
pytest test/end2end/ --ovoscope-bus-cov
pytest test/end2end/ --ovoscope-bus-cov --ovoscope-bus-cov-verbose
pytest test/end2end/ --ovoscope-bus-cov --ovoscope-bus-cov-include="my-skill"
pytest test/end2end/ --ovoscope-bus-cov --ovoscope-bus-cov-file=bus-coverage.json
```

The report shows which listeners of a skill ran, and which of its messages an `End2EndTest` compared.

## When a test fails

| Message | Cause |
| :--- | :--- |
| `got N messages, expected M` | The error lists the messages that arrived. An extra message is often a second answer or another engine. |
| `source doesnt match! expected 'skills' got 'None'` | A handler made a message with a new context. Use `message.forward` or `message.reply` in the skill. |
| `source doesnt match! expected 'sat-7' got 'skills'` | `entry_points` does not name the topic of the source message. |
| `capture timed out` | `ovos.utterance.handled` did not arrive in time. |
| `<skill_id> did not handle the utterance` | The skill is not loaded, another skill matched, or the intent handler raised. |

## More pages

| Page | Subject |
| :--- | :--- |
| `docs/usage-guide.md` | Test patterns for Adapt, Padatious, converse and fallback |
| `docs/lost-context.md` | `lost_context` and `satellite_utterance` |
| `docs/end2end-test.md` | All arguments of `End2EndTest` |
| `docs/capture-session.md` | `CaptureSession` |
| `docs/minicroft.md` | `MiniCroft` and `get_minicroft()` |
| `docs/cli.md` | The `ovoscope` command |
| `docs/bus-coverage.md` | Bus coverage |
| `docs/ci-integration.md` | GitHub Actions |
| `docs/gui-testing.md` | GUI messages |
| `docs/audio-testing.md` | Audio playback and TTS |
| `docs/listener.md`, `docs/voice-loop.md` | Listener, VAD and wake word |
| `docs/phal.md` | PHAL plugins |
| `docs/ocp.md`, `docs/media-testing.md` | Media search and playback |
| `docs/pydantic-integration.md` | Typed messages |
