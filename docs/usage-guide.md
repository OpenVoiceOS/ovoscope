# Usage guide

<!-- agent-hint
covers: test patterns for skills with CaptureSession and End2EndTest
source: ovoscope/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: end2end-test.md, capture-session.md
-->

This page shows how to test a skill. Most examples use `ovos-skill-hello-world`.

```bash
uv pip install --prerelease=allow ovoscope ovos-skill-hello-world pytest
```

The examples with a `test_` function run with pytest. The other examples are plain Python statements.
The `minicroft` fixture starts one `MiniCroft` for each test class.

## Check which intent matched

```python
from ovos_bus_client.message import Message
from ovos_bus_client.session import Session
from ovoscope import CaptureSession

SKILL_ID = "ovos-skill-hello-world.openvoiceos"


def run(minicroft, text, lang="en-US"):
    session = Session("guide")
    session.lang = lang
    session.pipeline = ["ovos-padacioso-pipeline-plugin-high"]
    utterance = Message("recognizer_loop:utterance",
                        {"utterances": [text], "lang": lang},
                        {"session": session.serialize()})
    capture = CaptureSession(minicroft)
    assert capture.capture(utterance, timeout=20)
    return capture.finish()


class TestIntents:
    skill_ids = [SKILL_ID]

    def test_greetings(self, minicroft):
        messages = run(minicroft, "hello world")
        types = [m.msg_type for m in messages]
        assert any(t.startswith(f"{SKILL_ID}:greetings") for t in types)

    def test_no_match(self, minicroft):
        types = [m.msg_type for m in run(minicroft, "zorbax flibnork")]
        assert "ovos.intent.unmatched" in types
```

The session selects the pipeline for the utterance. A session with one stage makes the match predictable.

## Check the whole message sequence

[`End2EndTest`](end2end-test.md) compares the type, the data and the context of each message with an expected list.
The list is long, so record it one time and replay it.

```python
from ovos_bus_client.message import Message
from ovoscope import End2EndTest

SKILL_ID = "ovos-skill-hello-world.openvoiceos"

utterance = Message("recognizer_loop:utterance",
                    {"utterances": ["hello world"], "lang": "en-US"})

test = End2EndTest.from_message(utterance, skill_ids=[SKILL_ID], timeout=20)
test.save("test/fixtures/hello_world.json")
```

```python
from ovoscope import End2EndTest

test = End2EndTest.from_path("test/fixtures/hello_world.json")
test.test_msg_context = False
test.execute(timeout=20)
```

`from_message` starts and stops its own `MiniCroft`.
`save()` replaces the session location with a fixed location.
The context holds values that change on each run, so the replay turns the context check off
([issue 279](https://github.com/OpenVoiceOS/ovoscope/issues/279)).

## Test a conversation

Give `from_message` a list of messages to record several turns.
A message with no session receives the session of the last captured message.

```python
from ovos_bus_client.message import Message
from ovoscope import End2EndTest

SKILL_ID = "ovos-skill-hello-world.openvoiceos"

turns = [Message("recognizer_loop:utterance", {"utterances": [text], "lang": "en-US"})
         for text in ("hello world", "how are you")]

test = End2EndTest.from_message(turns, skill_ids=[SKILL_ID])
```

## Test a skill that is not installed

Give a skill class to `get_minicroft` with `extra_skills`.
A test can also send a message that is not an utterance. `MiniCroft.inject_message` does the same without a capture.

```python
from ovos_bus_client.message import Message
from ovos_workshop.skills import OVOSSkill
from ovoscope import CaptureSession, get_minicroft


class EchoSkill(OVOSSkill):
    def initialize(self):
        self.add_event("unittest.echo", self.handle_echo)

    def handle_echo(self, message):
        self.speak(message.data["text"])


def test_echo():
    minicroft = get_minicroft([], extra_skills={"echo.test": EchoSkill})
    try:
        capture = CaptureSession(minicroft, eof_msgs=["speak"])
        assert capture.capture(Message("unittest.echo", {"text": "pong"}), timeout=10)
        assert "pong" in [m.data.get("utterance") for m in capture.finish()]
    finally:
        minicroft.stop()
```

## Test a second language

Name the other languages when you start the `MiniCroft`, and set the language on the session.

```python
from ovoscope import get_minicroft

minicroft = get_minicroft(["ovos-skill-hello-world.openvoiceos"], secondary_langs=["pt-PT"])
```

Use a sentence from the `locale/` directory of the skill for that language.

## More harnesses

- [PHAL plugins](phal.md)
- [TTS, playback and audio services](audio-testing.md)
- [Wake word, VAD and STT](listener.md)
- [GUI messages](gui-testing.md)
- [Media players and providers](media-testing.md)

---

[← Prev](index.md) · [Home](index.md) · [Next →](cli.md)
