# Multi-engine benchmark

<!-- agent-hint
covers: ovoscope.golden, several intent engines on the same golden rows, with no MiniCroft
source: ovoscope/golden.py
generated: no
verify: python3 docs/check_examples.py
see: cli.md
-->

`ovoscope.golden` runs the golden rows of a skill on several intent engines.
It starts no `MiniCroft` and no bus. It loads each pipeline plugin by its entry point,
registers the intents of the skill and calls the match method of the plugin.

To run rows on a real intent service, use the [`ovoscope golden`](cli.md#ovoscope-golden) command.

```bash
uv pip install --prerelease=allow 'ovoscope[engines]'
```

The `engines` extra holds `nebulento`, `ovos-m2v-pipeline` and `ovos-spec-tools`.
Padatious and Padacioso come with `ovos-core[plugins]`.

## Run a benchmark

```python
from ovoscope.golden import (assert_gates, build_engine_intents, load_golden_rows,
                             run_golden_suite, write_predictions)

rows = load_golden_rows("test/end2end/golden_utterances.jsonl")
groups = {("my-skill.openvoiceos", "en-us"): build_engine_intents("locale", "en-us")}

scoreboard, predictions = run_golden_suite(rows, groups)
write_predictions(predictions, "results")
assert_gates(scoreboard)
```

The `lang` of a group is the name of the directory under `locale/`.
`assert_gates` raises `AssertionError` when a gating engine fails its gate.
For each such engine, the message lists at most ten missed rows. `scoreboard` holds all of them in `failures`.

## Row format

The file has one JSON object on each line.

```json
{"utterance": "what's the weather", "lang": "en-us", "skill_id": "my-skill.openvoiceos", "expected_intent": "CurrentWeather", "core": true}
```

- `expected_intent` can also have the name `intent_label`. A `null` value means that no engine must match.
- `core: true` marks a row that each gating engine must match.
- Other fields stay with the row as provenance.

## Engines

| Engine id | Plugin | Gate |
| :--- | :--- | :--- |
| `padatious-medium` | `ovos-padatious-pipeline-plugin` | Gating |
| `padacioso-medium` | `ovos-padacioso-pipeline-plugin` | Gating |
| `nebulento-medium` | `ovos-nebulento-pipeline-plugin` | Gating |
| `m2v-prototype` | A model2vec stand-in in this module | Not gating by default |

A gating engine passes when it matches all rows. The three template engines use a confidence threshold of 0.8.
The `m2v-prototype` engine averages the vectors of each intent. This is not the algorithm of `ovos-m2v-pipeline`,
so read its number as an indication only. It uses the model `minishlab/potion-base-8M` and the threshold 0.45.
`write_predictions` leaves its rows out.

An engine that cannot run has an `unavailable` entry with the reason `not-installed`, `no-model` or `init-error`.
An unavailable gating engine fails its gate.

## Add an engine

A plugin with `register_intent`, `calc_intent` and `match_<tier>` methods runs with `GenericOPMAdapter`.
Describe it with a `FighterSpec`: the engine id, the entry point, the tier, the configuration and the package name.
Give the adapters to `run_golden_suite` in `engines`. For another kind of plugin, subclass `EngineAdapter`.

## run_golden_suite

<!-- check: params golden:run_golden_suite -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `rows` | required | The rows |
| `intents_by_group` | required | `{(skill_id, lang): {intent: [lines]}}` |
| `entities_by_group` | `None` | `{(skill_id, lang): {name: [values]}}` from `build_engine_entities` |
| `slot_types_by_group` | `None` | Types of the slots, from `build_engine_slot_types` |
| `engines` | `None` | Adapters. With `None`, the four engines above |
| `gating_engines` | `DEFAULT_GATING_ENGINES` | Ids of the gating engines |
| `m2v_gating` | `False` | Make `m2v-prototype` gating |
| `m2v_threshold` | `None` | Another threshold for `m2v-prototype` |
| `dataset_id` | `golden-utterances` | Written into the prediction rows |
| `dataset_revision` | `None` | Written into the prediction rows |

The function returns a scoreboard and a list of `PredictionRow` objects.
The scoreboard maps each engine id to its counts, its gate result and the list of missed rows.
`write_predictions` writes `predictions/<lang>/<engine id>.jsonl`, the layout that `ovos-plugin-arena` reads.

## Typed slots

A template can give a slot a type, such as `set the brightness to {number:b}`.
`build_engine_slot_types` reads these types.
With `slot_types_by_group` and `ovos-typed-slots-transformer` installed, the runner adds the typed slot map to each utterance.
Each prediction row then holds `typed_slots`.

---

[← Prev](m2v-routing.md) · [Home](index.md) · [Next →](pydantic-integration.md)
