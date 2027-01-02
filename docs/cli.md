# CLI and pytest plugin

<!-- agent-hint
covers: the ovoscope and ovoscope-setup commands, their flags and exit codes, the pytest options
source: ovoscope/cli.py, ovoscope/setup_skill.py, ovoscope/pytest_plugin.py, ovoscope/golden_minicroft.py, ovoscope/generate.py
generated: no
verify: python3 docs/check_examples.py
see: m2v-routing.md, ci-integration.md
-->

The package installs two commands, `ovoscope` and `ovoscope-setup`, and a pytest plugin.

## Commands

| Subcommand | Use |
| :--- | :--- |
| [`golden`](#ovoscope-golden) | Run golden-utterance rows on a real intent service |
| [`generate`](#ovoscope-generate) | Draft golden rows from the templates of a skill |
| [`record`](#ovoscope-record) | Record a fixture file |
| [`run`](#ovoscope-run) | Replay a fixture file |
| [`diff`](#ovoscope-diff) | Compare two fixture files |
| [`validate`](#ovoscope-validate) | Check the structure of fixture files |
| [`coverage`](#ovoscope-coverage) | Count end-to-end tests in a workspace |
| [`bus-coverage`](#ovoscope-bus-coverage) | Report the bus handlers that fixtures reach |
| [`known-misroutes`](#ovoscope-known-misroutes) | List the requests that model2vec routes wrong |

## ovoscope golden

The command runs the rows of `golden_utterances*.jsonl` files through one `MiniCroft` for each language.
It reads the intent that fired from the bus.

```bash
ovoscope golden --rows 'test/end2end/golden_utterances_*.jsonl' \
    --skill ovos-skill-parrot.openvoiceos --checkout . --out golden-results
```

<!-- check: flags golden -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `--rows` | required | One or more globs of golden files |
| `--skill` | required | The skill id, which is its entry point name |
| `--checkout` | `.` | The directory that the loaded skill must come from |
| `--locales` | `None` | Comma-separated languages. With no value, all languages run |
| `--pipeline` | `None` | A preset, or comma-separated pipeline ids. With no value, the preset is `repo` |
| `--out` | `None` | Directory for `scoreboard.json` and `predictions.jsonl` |
| `--timeout` | `20.0` | Seconds to wait for each utterance |
| `--processes` | `auto` | `auto`, `per-locale` or `single` |

### Pipeline presets

| Preset | What boots |
| :--- | :--- |
| `repo` | The list in `[tool.ovoscope] pipeline` of the `pyproject.toml` of the checkout. With no list, the [lean default pipeline](minicroft.md#lean-default-pipeline) |
| `m2v-prototype` | The model2vec prototype mode, low stage only |
| `m2v-dual` | The model2vec classifier and prototype mode together |

The two model2vec presets load the model `OpenVoiceOS/ovos-m2v-intents-multilingual`.
A preset cannot be mixed with pipeline ids.

```toml
[tool.ovoscope]
pipeline = [
  "ovos-padatious-pipeline-plugin-high",
  "ovos-padacioso-pipeline-plugin-high",
]
```

### Processes

With `auto`, a model2vec preset starts one Python process for each language. Other pipelines use one process.
A model2vec boot holds its model in memory, and `MiniCroft.stop()` does not release all of it.
`per-locale` starts one process for each language with any pipeline. `single` uses one process.

Each worker process has a time limit of 900 seconds plus the number of rows times `--timeout`.
The environment variable `OVOSCOPE_WORKER_TIMEOUT` sets the limit in seconds.

### Coverage gaps

A machine-drafted row holds `"machine_generated": true`, and no native speaker confirmed its sentence.
A miss on such a row is a coverage gap when the skill has the expected resource name for that language.
If the skill has no resource with that name, the row is a normal miss, and the message names it.
The command reads the names from `locale/<lang>` of the directory that the skill loads its resources from.
A row with `"source": "generated"` is never a coverage gap.

### Exit codes of golden

| Code | Meaning |
| :--- | :--- |
| 0 | All scored rows matched. A `needs_manual` row and a coverage gap are not scored |
| 1 | A row missed |
| 2 | No row loaded |
| 3 | The skill did not load from `--checkout`, or reads its resources from outside it |
| 4 | All rows are `needs_manual` |
| 5 | The run could not boot, or a worker failed or timed out |
| 6 | All measured rows are coverage gaps |

## ovoscope generate

Many skills have no golden file. `generate` reads the `locale/<lang>/*.intent` and `*.entity` files of a checkout.
It writes rows that `ovoscope golden` can run.

```bash
ovoscope generate --skill ovos-skill-hello-world.openvoiceos --checkout . \
    --lang en-US --out generated_en-US.jsonl
ovoscope golden --rows generated_en-US.jsonl \
    --skill ovos-skill-hello-world.openvoiceos --checkout .
```

<!-- check: flags generate -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `--skill` | required | The skill id that each row holds |
| `--checkout` | `.` | The directory to read `locale/` from |
| `--lang` | `None` | Language to draft. Repeat it or separate with commas. With no value, all languages |
| `--out` | `None` | The `.jsonl` file, or the cases directory. With no value, `golden` rows go to standard output. `intent-cases` needs this flag |
| `--format` | `golden` | `golden` rows, or `intent-cases` files |
| `--max-per-intent` | `10` | Maximum rows for each intent and language. At least 1 |
| `--slot` | `None` | `NAME=VALUE` for a slot with no `.entity` file. Repeat it for more slots |
| `--report` | `None` | JSON file with the rows for each intent, the skipped templates and the warnings |
| `--force` | `False` | Overwrite output files that exist |

A slot takes its values from its `.entity` file, then from `--slot`, then from a small table of defaults.
A free-text slot such as `{query}` has no default.
The command skips a template that `ovos_spec_tools.expand` rejects. It also skips a sample with an empty slot.
It prints each skipped template to standard error.

Each row holds `"source": "generated"` and `"machine_generated": true`.
A generated row shows that the intent is reachable. It does not show that the skill understands other sentences.

```bash
ovoscope generate --skill my-skill.openvoiceos --format intent-cases \
    --out test/end2end/cases
```

This command writes [intent case files](intent-cases.md).

| Code | Meaning |
| :--- | :--- |
| 0 | Rows written |
| 1 | An `ERROR:` line, for example a locale file that is not UTF-8 text |
| 2 | No rows, or a usage error |
| 3 | An output file exists and `--force` is not set |

## ovoscope record

By default, the command loads the skills in its own process, sends one utterance and saves the messages.

```bash
ovoscope record --skill-id ovos-skill-hello-world.openvoiceos \
    --utterance "hello world" --output fixture.json
```

With `--live`, it sends the utterance to a running OVOS instance and records the answer.

```bash
ovoscope record --live --bus-url ws://localhost:8181/core \
    --utterance "what time is it" --output time_fixture.json
```

<!-- check: flags record -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `--skill-id` | `None` | Skill ids to load, after one flag |
| `--utterance` | required | The utterance text |
| `--output` | required | The fixture file to write |
| `--lang` | `en-US` | Language of the utterance |
| `--pipeline` | `None` | Comma-separated pipeline ids |
| `--timeout` | `20.0` | Capture timeout in seconds |
| `--live` | `False` | Record from a running instance |
| `--bus-url` | `None` | Message bus URL for `--live`. The command then uses `ws://localhost:8181/core` |

The saved file replaces the session location with a fixed location.

## ovoscope run

```bash
ovoscope run test/fixtures/hello.json --verbose
```

<!-- check: flags run -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `fixture` | required | The fixture file |
| `--verbose` | `False` | Print the failure. The short form is `-v` |
| `--timeout` | `30.0` | Execution timeout in seconds |

The command exits 0 on success and 1 on failure.

A recorded fixture compares values that change on each run, such as `context.utterance_id`
([issue 279](https://github.com/OpenVoiceOS/ovoscope/issues/279)).
To replay such a file, set `"test_msg_context": false` in the JSON.

## ovoscope diff

```bash
ovoscope diff expected.json actual.json
```

<!-- check: flags diff -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `expected` | required | The reference fixture |
| `actual` | required | The fixture to compare |
| `--no-color` | `False` | No ANSI colors |
| `--include-context` | `False` | Compare the `context` fields too |

The command exits 0 when the files are equal and 1 when they differ.

## ovoscope validate

```bash
ovoscope validate test/fixtures/*.json
```

<!-- check: flags validate -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `fixtures` | required | One or more fixture files |

Each file must have `source_message` and `expected_messages`, and `expected_messages` must be a list.
With the `pydantic` extra, the command also checks each message against `ovos-pydantic-models`.
It exits 0 when all files pass and 1 when one fails.

## ovoscope coverage

The command scans the directories of a workspace for OVOS plugin repositories and reports their end-to-end tests.

```bash
ovoscope coverage path/to/workspace --format json
```

<!-- check: flags coverage -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `workspace` | required | The workspace root |
| `--format` | `table` | `table` or `json` |

## ovoscope bus-coverage

The command runs the fixture files under a directory, or one file, and reports [bus coverage](bus-coverage.md).

```bash
ovoscope bus-coverage test/fixtures/ --verbose
```

<!-- check: flags bus-coverage -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `test_dir` | required | A directory of fixture files, or one file |
| `--skill-id` | `None` | Use only the fixtures that load this skill |
| `--format` | `table` | `table` or `json` |
| `--verbose` | `False` | Print one row for each message type. The short form is `-v` |

## ovoscope known-misroutes

The command runs an end-to-end suite and writes the requests that go wrong.
See [the list of known misroutes](m2v-routing.md#the-list-of-known-misroutes).

```bash
ovoscope known-misroutes test/end2end --runs 5 \
    --issue OpenVoiceOS/ovos-skill-weather#123
```

<!-- check: flags known-misroutes -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `paths` | `["test/end2end"]` | Test files or directories |
| `--pytest-args` | `[]` | Options for pytest in one string, for example `--pytest-args='-n 4'` |
| `--runs` | `5` | Runs of the suite, each in a new process |
| `--output` | `test/end2end/known_misroutes.json` | The list to write. The short form is `-o` |
| `--issue` | `None` | `OWNER/REPO#NUMBER` of the issue for each added row |
| `--check-issues` | `None` | Run no test. Check the issues of a list file |

Without `--issue`, the command does not write an added row. It prints the row.
The command exits 0 when it writes the list. It exits 1 when a row has no open issue or when it cannot write the list.

With `--check-issues`, the command exits 0 when no issue is closed or missing, 1 when one is, and 2 when it cannot read the list.
See [the check of the issues](m2v-routing.md#the-check-of-the-issues).

## ovoscope-setup

The command installs the ovoscope skill file and documents into Claude Code or Gemini CLI.
It downloads the files from GitHub.

```bash
ovoscope-setup
ovoscope-setup --claude
ovoscope-setup --gemini --path path/to/project
```

<!-- check: flags setup -->

| Flag | Default | Effect |
| :--- | :--- | :--- |
| `--claude` | `False` | Install for Claude Code, in `~/.claude/skills/ovoscope/` |
| `--gemini` | `False` | Install for Gemini CLI, in `<path>/.gemini/skills/ovoscope/` |
| `--path` | `None` | Project root for the Gemini install. The default is the current directory |
| `--no-docs` | `False` | Do not download the documents |
| `--uninstall` | `False` | Remove the skill |
| `--list` | `False` | Show the tools that it finds, and install nothing |

With no `--claude` and no `--gemini`, the command installs for the tools that it finds on `PATH`.

## pytest options

The plugin loads with pytest after you install ovoscope.
It provides the [`minicroft` fixture](index.md#quickstart) and these options.

<!-- check: pytest-options -->

| Option | Default | Effect |
| :--- | :--- | :--- |
| `--ovoscope-bus-cov` | `False` | Record [bus coverage](bus-coverage.md) for all `End2EndTest` runs |
| `--ovoscope-bus-cov-file` | `None` | Save the coverage report as JSON |
| `--ovoscope-bus-cov-verbose` | `False` | List the message types in the terminal |
| `--ovoscope-bus-cov-include` | `None` | Report only the components that match this regular expression |
| `--ovoscope-bus-cov-exclude` | `None` | Leave out the components that match this regular expression |
| `--ovoscope-accuracy-report` | `None` | Write the [intent case](intent-cases.md) accuracy report as JSON |
| `--ovoscope-accuracy-min` | `None` | Fail the session when the pass rate is below this value, 0.0 to 1.0 |
| `--ovoscope-accuracy-baseline` | `None` | An earlier JSON report. Fail the session when a case that passed in that report fails |
| `--ovoscope-accuracy-tolerant` | `False` | Mark each intent case failure as xfail. Only the gate fails the session |
| `--ovoscope-accuracy-md` | `None` | Write the accuracy report as Markdown |
| `--ovoscope-accuracy-top-n` | `10` | Number of hardest utterances in the Markdown report |
| `--ovoscope-routing-outcomes` | `None` | Write the result of each routing check to a file |

Two ini keys control the [routing gate](m2v-routing.md).

<!-- check: pytest-options -->

| Ini key | Default | Effect |
| :--- | :--- | :--- |
| `ovoscope_min_routing_rate` | `None` | Minimum share of correct routing checks. With no value, 0.8 |
| `ovoscope_known_misroutes` | `""` | Path of the list of known misroutes |

---

[← Prev](usage-guide.md) · [Home](index.md) · [Next →](ci-integration.md)
