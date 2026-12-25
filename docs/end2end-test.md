# End2EndTest

<!-- agent-hint
covers: the fields, checks, recording and fixture files of End2EndTest
source: ovoscope/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: capture-session.md, minicroft.md
-->

`End2EndTest` holds one test as data. It sends the source messages, records the answer and compares it with a list.

```python
from ovos_bus_client.message import Message
from ovos_bus_client.session import Session
from ovoscope import End2EndTest

session = Session("end2end")
utterance = Message("recognizer_loop:utterance",
                    {"utterances": ["zorbax flibnork"], "lang": "en-US"},
                    {"session": session.serialize(), "source": "sat", "destination": "skills"})

End2EndTest(
    skill_ids=[],
    source_message=utterance,
    expected_messages=[
        utterance,
        Message("mycroft.audio.play_sound"),
        Message("ovos.intent.unmatched"),
        Message("ovos.utterance.handled"),
    ],
).execute()
```

This is the sequence of an utterance that nothing matches.

## Test content

<!-- check: params ovoscope:End2EndTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `skill_ids` | required | Skills to load |
| `source_message` | required | One message or a list of messages to send in order |
| `expected_messages` | required | `Message` objects in the expected order. A string raises `TypeError` |
| `expected_boot_sequence` | `[]` | Messages to compare with `MiniCroft.boot_messages` |
| `final_session` | `None` | A `Session` with the expected values of the [final session check](#check-switches) |

## Capture

<!-- check: params ovoscope:End2EndTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `eof_msgs` | `DEFAULT_EOF` | Types that end the capture: `ovos.utterance.handled` |
| `eof_count` | `1` | Number of end messages to wait for |
| `ignore_messages` | `DEFAULT_IGNORED` | Types to discard. Each name is exact |
| `ignore_gui` | `True` | Also discard the [GUI topics](capture-session.md#ignored-messages) |
| `async_messages` | `[]` | Types to record apart, with no order |
| `skill_id` | `None` | Keep only the messages with this `context.skill_id` |
| `pipeline_id` | `None` | Keep only the messages with this `context.pipeline_id` |

When `skill_id` or `pipeline_id` is set, the routing check does not run.

## Routing and active skills

<!-- check: params ovoscope:End2EndTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `entry_points` | `DEFAULT_ENTRY_POINTS` | After these types, expect `source` and `destination` of the reply, swapped |
| `flip_points` | `DEFAULT_FLIP_POINTS` | After these types, swap the expected pair |
| `keep_original_src` | `DEFAULT_KEEP_SRC` | These types keep the pair of the first source message |
| `inject_active` | `[]` | Skills to activate in the session before the test |
| `activation_points` | `DEFAULT_ACTIVATION` | After these types, `context.skill_id` must be active |
| `deactivation_points` | `DEFAULT_DEACTIVATION` | After these types, `context.skill_id` must not be active |
| `disallow_extra_active_skills` | `False` | Fail when another skill is active |

`DEFAULT_ENTRY_POINTS` holds `recognizer_loop:utterance` only.
A test that sends `ovos.utterance.handle` needs `entry_points=["ovos.utterance.handle"]`
([issue 276](https://github.com/OpenVoiceOS/ovoscope/issues/276)).

## Check switches

<!-- check: params ovoscope:End2EndTest -->

| Field | Default | Check |
| :--- | :--- | :--- |
| `test_message_number` | `True` | The number of messages |
| `test_msg_type` | `True` | The type of each message |
| `test_msg_data` | `True` | Each expected data key has the expected value |
| `test_msg_context` | `True` | Each expected context key has the expected value |
| `test_routing` | `True` | `source` and `destination` |
| `test_active_skills` | `True` | The active skills of the session |
| `test_final_session` | `True` | `final_session`, when it is set |
| `test_boot_sequence` | `True` | `expected_boot_sequence`, when it is set |
| `test_async_messages` | `True` | All `async_messages` types arrived |
| `test_async_message_number` | `True` | The number of async messages |

The data check and the context check read only the keys of the expected message.
The boot check compares the two lists position by position, up to the end of the shorter list.

The `final_session` check compares the active skills with the session of the last message.
The other compared fields are the language, pipeline, system unit, date format, time format, site id, session id and both blacklists.
The check compares them with the session of the first source message.
With `test_active_skills`, each compared message for which a skill must be active replaces that session.
The check then uses the session of the last such message.

## Run control

<!-- check: params ovoscope:End2EndTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `verbose` | `True` | Print each check |
| `minicroft` | `None` | A `MiniCroft` to use. With `None`, the test starts one and stops it |
| `managed` | `False` | `execute()` sets this when it starts the instance |
| `track_bus_coverage` | `False` | Record [bus coverage](bus-coverage.md) |
| `print_bus_coverage` | `False` | Print one coverage line after the run |

## Methods

<!-- check: members ovoscope:End2EndTest -->

| Method | Effect |
| :--- | :--- |
| `execute(timeout=30)` | Run the test and return the recorded messages. A failed check or a capture timeout raises `AssertionError`. An expected key that is absent raises `KeyError` |
| `assert_spoke(text, lang="en-US", timeout=30)` | Run the test, then require a `speak` message with this text. All checks of `execute` also run |
| `from_message(message, skill_ids, ...)` | Record the answer to one message or a list, and return a test |
| `serialize(anonymize=True)` | Return the test as a dictionary |
| `save(path, anonymize=True)` | Write the dictionary as JSON |
| `deserialize(data)` | Load a test from a dictionary or a JSON string |
| `from_path(path)` | Load a test from a file |

## One MiniCroft for many tests

```python
from ovoscope import End2EndTest, get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"])
try:
    for source, expected in cases:
        End2EndTest(skill_ids=[], minicroft=minicroft,
                    source_message=source, expected_messages=expected).execute()
finally:
    minicroft.stop()
```

## Recording

```python
from ovoscope import End2EndTest

test = End2EndTest.from_message(utterance, skill_ids=["my-skill.openvoiceos"], timeout=20)
test.save("test/fixtures/hello.json")
```

`from_message` also accepts `eof_msgs`, `flip_points`, `ignore_messages`, `ignore_gui` and `async_messages`.
It passes other keyword arguments to `get_minicroft`.

## Fixture files

The file holds `skill_ids`, `source_message`, `expected_messages`, `eof_msgs`, `ignore_messages`, `ignore_gui`,
`flip_points`, `test_msg_type`, `test_msg_data`, `test_msg_context` and `test_routing`.
It does not hold `eof_count`, `entry_points`, `keep_original_src`, `async_messages` or `final_session`.
Set those in code after `from_path`.

With `anonymize=True`, the session location in each message becomes latitude 0, longitude 0 and `Europe/Lisbon`.
Other data stays as recorded, so read a fixture before you commit it.

A recorded test compares values that change on each run, such as `context.utterance_id`.
Set `test_msg_context=False` to replay it ([issue 279](https://github.com/OpenVoiceOS/ovoscope/issues/279)).

---

[← Prev](capture-session.md) · [Home](index.md) · [Next →](pipeline.md)
