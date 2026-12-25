# E2EPipelineHarness

<!-- agent-hint
covers: ovoscope.e2e, the unittest base class for one pipeline plugin and its bus helpers
source: ovoscope/e2e.py
generated: no
verify: python3 docs/check_examples.py
see: pipeline.md
-->

`ovoscope.e2e` tests one intent pipeline plugin with raw bus messages. No skill is necessary.
A test registers its own intents, sends an utterance and waits for the dispatch message.

```python
from ovoscope.e2e import E2EPipelineHarness, register_padatious_intent


class TestNebulento(E2EPipelineHarness):
    PIPELINE_ID = "ovos-nebulento-pipeline-plugin"
    CONFIG_KEY = "ovos-nebulento-pipeline-plugin"

    def test_match(self):
        name = f"{self.SKILL_ID}:greeting"
        register_padatious_intent(self.bus, name, ["hello", "hi there"], skill_id=self.SKILL_ID)
        assert self.send_and_capture("hello", [name]) is not None

    def test_no_match(self):
        self.expect_no_match("zorbax flibnork")
```

## Class attributes

`E2EPipelineHarness` is a `unittest.TestCase`.

<!-- check: attrs e2e:E2EPipelineHarness -->

| Attribute | Default | Effect |
| :--- | :--- | :--- |
| `PIPELINE_ID` | `""` | The pipeline stage to load. Empty skips the class |
| `CONFIG_KEY` | `""` | The key under `intents` in the configuration. Empty skips the class |
| `PLUGIN_CONFIG` | `{}` | The configuration of the plugin |
| `SKILL_ID` | `test_skill_ovoscope` | The skill id of the registrations. Detached before each test |
| `DEFAULT_LANG` | `en-US` | Language of the utterances |
| `STARTUP_MAX_WAIT` | `60.0` | Seconds to wait for the ready state |
| `MODERNIZE` | `True` | Passed to `MiniCroft` |
| `EMIT_LEGACY` | `True` | Passed to `MiniCroft` |

The harness finds the plugin object by `PIPELINE_ID`.
Use an id with no `-high`, `-medium` or `-low` suffix.
One `MiniCroft` serves the whole class.

## Members

<!-- check: members e2e:E2EPipelineHarness -->

| Member | Use |
| :--- | :--- |
| `mc` | The `MiniCroft` |
| `bus` | The bus of that instance |
| `pipeline` | The loaded plugin object |
| `make_utterance(utterance, session=None)` | Build a `recognizer_loop:utterance` message |
| `send_and_capture(utterance, expected_types, timeout=5.0, session=None)` | Return the first message of an expected type, or `None` |
| `expect_no_match(utterance, timeout=2.0, session=None)` | Require `complete_intent_failure` |

## Functions for pytest

These functions work with a `FakeBus` or a `MessageBusClient`. They are all in `ovoscope.e2e`.

| Function | Effect |
| :--- | :--- |
| `make_session(session_id="ovoscope-test", pipeline=None, ...)` | Build a `Session` |
| `make_utterance_message(utterance, lang="en-US", session=None)` | Build the utterance message |
| `wait_for_match(bus, expected_types, timeout=5.0, emit=None)` | Return the first match, or `None` |
| `wait_for_failure(bus, timeout=2.0)` | Return `True` when `complete_intent_failure` arrives |

`wait_for_match` blocks. Give the message as `emit`, so that the function subscribes before it sends.

```python
from ovoscope.e2e import make_utterance_message, wait_for_match

message = wait_for_match(bus, ["my-skill:greeting"], emit=make_utterance_message("hello"))
```

## Registration functions

| Function | Engines | Sends |
| :--- | :--- | :--- |
| `register_padatious_intent(bus, name, samples, ...)` | Padatious, Padacioso, Nebulento | `padatious:register_intent` |
| `register_padatious_entity(bus, name, samples, ...)` | Padatious, Padacioso, Nebulento | `padatious:register_entity` |
| `register_adapt_vocab(bus, entity_type, words, ...)` | Adapt, Palavreado | `register_vocab`, one for each word |
| `register_adapt_intent(bus, builder, ...)` | Adapt, Palavreado | `register_intent` |
| `detach_intent(bus, intent_name, ...)` | All | `detach_intent` |
| `detach_skill(bus, skill_id)` | All | `detach_skill` |

Give `skill_id` on each call. It goes into the message context, and a plugin can then detach the skill.
A registration with no `skill_id` logs a warning.
Each function waits `settle` seconds after it sends, `0.1` by default.

---

[← Prev](pipeline.md) · [Home](index.md) · [Next →](intent-cases.md)
