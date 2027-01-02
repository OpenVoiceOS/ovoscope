# MiniCroft

<!-- agent-hint
covers: MiniCroft, get_minicroft, get_m2v_minicroft, pipeline constants, timeouts
source: ovoscope/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: capture-session.md, end2end-test.md
-->

`MiniCroft` is a subclass of the OVOS Core `SkillManager` that runs on a `FakeBus`.
It loads only the skills that you name, and it runs the intent service in the test process.

## get_minicroft

```python
from ovoscope import get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"])
# ... send messages on minicroft.bus
minicroft.stop()
```

The function creates a `MiniCroft`, starts it and waits until it is ready.

<!-- check: params ovoscope:get_minicroft -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `skill_ids` | required | One skill id or a list of skill ids |
| `max_wait` | `60` | Seconds to wait for the ready state. Then `TimeoutError` |
| `wait_for_trained` | `True` | Wait until the intent engines finish training |

It passes all other keyword arguments to `MiniCroft`.
Call `stop()` at the end of the test. `MiniCroft` changes process-wide settings and `stop()` restores them.
Run only one `MiniCroft` at a time in a process.

## MiniCroft arguments

<!-- check: params ovoscope:MiniCroft -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `skill_ids` | required | Skill ids of installed skill plugins |
| `enable_installer` | `False` | Start the skill installer service |
| `enable_intent_service` | `True` | Start the intent service |
| `enable_event_scheduler` | `False` | Start the event scheduler |
| `enable_file_watcher` | `False` | Watch the settings files |
| `enable_skill_api` | `True` | Start the skill API |
| `extra_skills` | `None` | `{skill_id: SkillClass}` for skills that are not installed |
| `isolate_config` | `True` | Ignore the user configuration files and clear the skill and intent blacklists |
| `default_pipeline` | `LEAN_DEFAULT_PIPELINE` | The session pipeline. A list replaces the default |
| `extra_pipelines` | `None` | Pipeline ids to add to the chosen pipeline |
| `lang` | `None` | The default language |
| `secondary_langs` | `None` | More languages that the intent engines load |
| `pipeline_config` | `None` | `{config key: dict}` under `intents` in the configuration |
| `modernize` | `True` | A legacy topic also reaches listeners of its `ovos.*` topic |
| `emit_legacy` | `True` | An `ovos.*` topic also reaches listeners of its legacy topic |
| `get_response_timeout` | `2.0` | Time limit for `get_response` of a skill in a test |
| `answer_gui_status` | `True` | Answer `gui.status.request` with `{"connected": False}`, as `ovos-gui` does with no screen connected |

`isolate_config` keeps the system configuration and the built-in defaults.

Set `answer_gui_status=False` in two cases:

- The test answers `gui.status.request` itself. The first answer counts.
- The test needs a device where the GUI service does not run. Each skill that asks for the GUI at its start then waits three seconds.

<!-- check: members ovoscope:MiniCroft -->

| Member | Use |
| :--- | :--- |
| `bus` | The `FakeBus` |
| `boot_messages` | The messages from construction to the ready state |
| `pipeline` | The session pipeline that the instance uses |
| `inject_message(message)` | Send a message to the bus |
| `stop()` | Stop the skills and restore the settings |

## Lean Default Pipeline

With no `default_pipeline`, `MiniCroft` uses `LEAN_DEFAULT_PIPELINE`.
It holds stop, converse, Adapt, Padatious, Padacioso and fallback stages.
`MiniCroft` blacklists the other installed pipeline plugins, so a boot does not load them.

To add one engine, use `extra_pipelines`.

```python
from ovoscope import M2V_PIPELINE, get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"], extra_pipelines=M2V_PIPELINE)
```

To replace the list, use `default_pipeline`.

```python
from ovoscope import ADAPT_PIPELINE, get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"], default_pipeline=ADAPT_PIPELINE)
```

`get_minicroft` raises `RuntimeError` when a pipeline plugin of the chosen list does not load.

### Pipeline constants

All of these names are in `ovoscope`.

<!-- check: constants -->

| Constant | Stages |
| :--- | :--- |
| `STOP_PIPELINE` | `ovos-stop-pipeline-plugin-high`, `ovos-stop-pipeline-plugin-medium`, `ovos-stop-pipeline-plugin-low` |
| `CONVERSE_PIPELINE` | `ovos-converse-pipeline-plugin` |
| `ADAPT_PIPELINE` | `ovos-adapt-pipeline-plugin-high`, `ovos-adapt-pipeline-plugin-medium`, `ovos-adapt-pipeline-plugin-low` |
| `PADATIOUS_PIPELINE` | `ovos-padatious-pipeline-plugin-high`, `ovos-padatious-pipeline-plugin-medium`, `ovos-padatious-pipeline-plugin-low` |
| `PADACIOSO_PIPELINE` | `ovos-padacioso-pipeline-plugin-high`, `ovos-padacioso-pipeline-plugin-medium`, `ovos-padacioso-pipeline-plugin-low` |
| `FALLBACK_PIPELINE` | `ovos-fallback-pipeline-plugin-high`, `ovos-fallback-pipeline-plugin-medium`, `ovos-fallback-pipeline-plugin-low` |
| `COMMON_QUERY_PIPELINE` | `ovos-common-query-pipeline-plugin` |
| `PERSONA_PIPELINE` | `ovos-persona-pipeline-plugin-high`, `ovos-persona-pipeline-plugin-low` |
| `M2V_PIPELINE` | `ovos-m2v-pipeline-high`, `ovos-m2v-pipeline-medium`, `ovos-m2v-pipeline-low` |
| `M2V_PROTOTYPE_PIPELINE` | `ovos-m2v-prototype-pipeline-low` |
| `NEBULENTO_PIPELINE` | `ovos-nebulento-pipeline-plugin` |
| `PALAVREADO_PIPELINE` | `palavreado` |

`LEAN_DEFAULT_PIPELINE`, `DEFAULT_TEST_PIPELINE` and `M2V_DUAL_PIPELINE` are longer lists in `ovoscope/__init__.py`.
`DEFAULT_TEST_PIPELINE` adds the common query stage and the low stages of Adapt, Padatious and Padacioso
to the lean set.
`is_pipeline_available(pipeline)` returns `True` when all stages of a list are installed.

## Training wait

After the ready state, `get_minicroft` waits for the intent engines to finish training.
It skips the wait when no skill registered an intent, or when no pipeline plugin trains.

| Environment variable | Default | Effect |
| :--- | :--- | :--- |
| `OVOSCOPE_TRAINED_TIMEOUT` | `180` | Seconds that an idle trainer can stay silent |
| `OVOSCOPE_TRAINED_MAX` | `600` | Seconds after which a busy trainer does not extend the wait |

When no `mycroft.skills.trained` message arrives within these limits, `get_minicroft` stops the instance
and raises `RuntimeError`. When a message arrived but the training is not complete at the limit,
it logs a warning and returns the instance.
`max_wait` limits only the wait for the ready state.
The bare `ovos-core` package has no pipeline matchers. ovoscope depends on `ovos-core[plugins]`.

## Multilingual Testing

Adapt and Padatious register intents for the default language.
To test other languages, name them in `secondary_langs`.

```python
from ovoscope import get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"], secondary_langs=["pt-PT", "de-DE"])
```

`lang` changes the default language.

```python
from ovoscope import get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"], lang="pt-PT", secondary_langs=["en-US"])
```

Training time grows with the number of languages. For a large set, increase `OVOSCOPE_TRAINED_MAX`.

## pytest-timeout Convention

The training wait can take `OVOSCOPE_TRAINED_MAX` plus `OVOSCOPE_TRAINED_TIMEOUT` seconds, which is 780 by default.
Set `pytest-timeout` to at least 900 seconds, or lower both variables.
A shorter `pytest-timeout` stops the test in its setup, and the failure looks like a boot failure.

## Pipeline configuration

`pipeline_config` replaces the configuration of a pipeline plugin for the test.
The key is the configuration key of the plugin under `intents`.

```python
from ovoscope import M2V_PIPELINE, M2V_PUBLISHED_MODEL, get_minicroft

minicroft = get_minicroft(["my-skill.openvoiceos"], default_pipeline=M2V_PIPELINE,
                          pipeline_config={"ovos_m2v_pipeline": {"model": M2V_PUBLISHED_MODEL}})
```

## model2vec boot

`get_m2v_minicroft` boots a `MiniCroft` that matches intents with model2vec.
It needs `ovos-m2v-pipeline`, which the `engines` extra installs.

```python
from ovoscope import M2V_PUBLISHED_MODEL, get_m2v_minicroft

minicroft = get_m2v_minicroft(["my-skill.openvoiceos"], model=M2V_PUBLISHED_MODEL, lang="en-US")
```

The default value of `model` is `M2V_MULTILINGUAL_MODEL`, a different checkpoint from the published one
([issue 271](https://github.com/OpenVoiceOS/ovoscope/issues/271)).
Name `M2V_PUBLISHED_MODEL` to test what a device loads.

With the defaults, two stages run. The classifier serves the labels that the model holds.
The prototype stage builds all other labels from the `.intent` files of the loaded skills.
The function raises `RuntimeError` when a label is in both engines or in neither.

<!-- check: params ovoscope:get_m2v_minicroft -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `skill_ids` | required | Skill ids to load |
| `model` | `M2V_MULTILINGUAL_MODEL` | The classifier checkpoint |
| `conf_high` | `0.7` | Classifier threshold of the high stage |
| `conf_medium` | `0.5` | Classifier threshold of the medium stage |
| `conf_low` | `0.15` | Classifier threshold of the low stage |
| `ignore_intents` | `None` | Labels that the classifier and the prototype stage must not use |
| `lang` | `None` | The default language |
| `secondary_langs` | `None` | More languages |
| `extra_pipeline_config` | `None` | More keys for the classifier configuration |
| `max_wait` | `300` | Seconds to wait for the ready state |
| `wait_for_trained` | `False` | Wait for the training |
| `prototype` | `True` | Run the prototype stage |
| `classifier` | `True` | Run the classifier stage |
| `prototype_ignore_intents` | `None` | Replaces the whole deny-list of the prototype stage, `ignore_intents` included |
| `prototype_conf_high` | `None` | Prototype threshold of the high stage. `None` keeps the plugin default |
| `prototype_conf_medium` | `None` | The same for the medium stage |
| `prototype_conf_low` | `None` | The same for the low stage |

With `classifier=False`, only the low prototype stage runs. With `prototype=False`, only the classifier runs.
With both `False`, the function raises `ValueError`.

## Boot messages

`boot_messages` holds each message that the bus carries from construction to the ready state.
It includes `mycroft.skills.train`. `End2EndTest.expected_boot_sequence` checks these messages.

---

[← Prev](ci-integration.md) · [Home](index.md) · [Next →](capture-session.md)
