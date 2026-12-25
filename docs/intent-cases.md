# Intent case files

<!-- agent-hint
covers: tests from .intent.test files, the expected messages, registration and pytest discovery
source: ovoscope/intent_cases.py, ovoscope/pytest_plugin.py
generated: no
verify: python3 docs/check_examples.py
see: cli.md, end2end-test.md
-->

`ovoscope.intent_cases` makes tests from text files. Each line of a file is one utterance.
The file name says which intent must match.

```text
test/end2end/cases/
    en-US/
        WhoAreYou.intent.test    # each line must match the intent WhoAreYou
        no_match.test            # no intent of the skill must match these lines
```

Empty lines and lines that start with `#` are ignored.
[`ovoscope generate --format intent-cases`](cli.md#ovoscope-generate) writes these files from the templates of a skill.

## Register the tests

```python
# test/end2end/test_intents.py
from pathlib import Path

from ovoscope.intent_cases import DEFAULT_IGNORE_MESSAGES, register_intent_case_tests
from ovoscope import PADACIOSO_PIPELINE

register_intent_case_tests(
    globals(),
    skill_id="my-skill.openvoiceos",
    handlers={"WhoAreYou": "MySkill.handle_who_are_you"},
    cases_dir=Path(__file__).parent / "cases",
    pipelines={"Padacioso": PADACIOSO_PIPELINE},
    ignore_messages=DEFAULT_IGNORE_MESSAGES + ["ovos.intent.matched",
                                               "ovos.intent.handler.start",
                                               "ovos.intent.handler.complete",
                                               "recognizer_loop:audio_output_start",
                                               "recognizer_loop:audio_output_end"],
)
```

The call adds one `unittest.TestCase` class for each pipeline family, here `TestPadacioso`.
Each class has one test for each pair of language and utterance.

## Expected messages

For a case with an intent, the test requires these message types in this order.

1. The source utterance.
2. `<skill_id>.activate`
3. `<skill_id>:<intent>`
4. `mycroft.skill.handler.start`, with the handler name from `handlers`
5. `mycroft.skill.handler.complete`
6. `ovos.utterance.handled`

The number of messages must match. ovos-core also sends `ovos.intent.matched`, `ovos.intent.handler.start`
and `ovos.intent.handler.complete`.
When the skill speaks, `MiniCroft` also sends `recognizer_loop:audio_output_start` and
`recognizer_loop:audio_output_end`.
Put all five in `ignore_messages`, as the example does.

For a line of `no_match.test`, the test requires the source utterance, `complete_intent_failure` and `ovos.utterance.handled`.
ovos-core sends the no-match message as `ovos.intent.unmatched`, so the type check of such a case fails with it.

`DEFAULT_IGNORE_MESSAGES` holds `speak` and `mycroft.audio.play_sound`, each with its `ovos.*` name,
and `ovos.common_play.stop.response`. A list that you give replaces this default.

## Pipeline families

With no `pipelines` argument, the families are `Padatious`, `Padacioso`, `M2V` and `DefaultPipeline`.
The shared `MiniCroft` boots the [lean default pipeline](minicroft.md#lean-default-pipeline), which does not load model2vec.
The `M2V` cases cannot match, so give `pipelines` without that family.

All classes share one `MiniCroft` for each pair of skill id and languages. Only one instance stays alive.
`m2v_warmup` limits the wait after the boot for the model2vec label sync, in seconds. The limit is at least 5 seconds.
When no intent registers in that time, the wait is 3.5 seconds longer. `0` skips the wait.

## IntentCase

<!-- check: params intent_cases:IntentCase -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `lang` | required | The language directory |
| `utterance` | required | The line |
| `intent` | required | The intent name with no `.intent` suffix, or `None` for no match |
| `source` | required | The file |

## Functions

`load_intent_cases(cases_dir, known_intents=None)` returns the cases, or an empty list when the directory is absent.
With `known_intents`, a file for another intent raises `AssertionError`.

`assert_intent_case` runs one case on a `MiniCroft`.

<!-- check: params intent_cases:assert_intent_case -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `minicroft` | required | A running instance with the skill |
| `skill_id` | required | The skill under test |
| `handlers` | required | `{intent name: handler name}` |
| `case` | required | An `IntentCase` |
| `pipeline` | required | The stages of the session |
| `ignore_messages` | `None` | Types to discard. A list replaces the default |
| `timeout` | `30` | Seconds for the case |

`register_intent_case_tests` creates the classes. It returns `{}` when the directory holds no case.

<!-- check: params intent_cases:register_intent_case_tests -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `target_globals` | required | `globals()` of the test module |
| `skill_id` | required | The skill under test |
| `handlers` | required | `{intent name: handler name}` for each intent of the case files. A `.intent` suffix is accepted |
| `cases_dir` | required | The directory of the language directories |
| `pipelines` | `None` | `{class suffix: stages}` |
| `ignore_messages` | `None` | Types to discard. A list replaces the default |
| `timeout` | `30` | Seconds for each case |
| `m2v_warmup` | `10.0` | Limit of the wait for model2vec, at least 5 seconds. `0` skips the wait |

## Discovery without a call

The pytest plugin reads each test module that contains the name `ovoscope_intent_cases`.
It then registers the classes from that dictionary, with `cases/` next to the module.

```python
# test/end2end/test_intents.py
from ovoscope import PADACIOSO_PIPELINE
from ovoscope.intent_cases import DEFAULT_IGNORE_MESSAGES

ovoscope_intent_cases = dict(
    skill_id="my-skill.openvoiceos",
    handlers={"WhoAreYou": "MySkill.handle_who_are_you"},
    pipelines={"Padacioso": PADACIOSO_PIPELINE},
    ignore_messages=DEFAULT_IGNORE_MESSAGES + ["ovos.intent.matched",
                                               "ovos.intent.handler.start",
                                               "ovos.intent.handler.complete",
                                               "recognizer_loop:audio_output_start",
                                               "recognizer_loop:audio_output_end"],
)
```

The dictionary also accepts `cases_dir`, `timeout` and `m2v_warmup`.
pytest does not collect `conftest.py` as a test module, so put the dictionary in a `test_*.py` file.
The [accuracy options](cli.md#pytest-options) report the pass rate of the cases.

---

[← Prev](e2e-pipeline-harness.md) · [Home](index.md) · [Next →](m2v-routing.md)
