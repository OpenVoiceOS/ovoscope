# ovoscope CLI

The `ovoscope` command-line tool provides nine subcommands: golden-utterance
runs on a real intent service, drafting golden rows from a skill's templates,
listing the known misroutes of a suite, and recording, replaying, diffing, validating and scanning E2E test fixtures.

## Installation

After installing the package (``pip install ovoscope``), the ``ovoscope``
command is available on your ``$PATH``.

```bash
ovoscope --help
```

---

## Subcommands

### `ovoscope record`: Record a fixture

**In-process recording** (default): loads the skill(s) inside the current
process using `MiniCroft` (`cli.py:cmd_record`).

```bash
ovoscope record \
    --skill-id ovos-skill-hello-world.openvoiceos \
    --utterance "hello" \
    --output fixture.json \
    --lang en-US \
    --timeout 20
```

**Live recording** from a running OVOS instance (`RemoteRecorder`, in
`remote_recorder.py:RemoteRecorder.record`):

```bash
ovoscope record --live \
    --bus-url ws://localhost:8181/core \
    --skill-id ovos-skill-date-time.openvoiceos \
    --utterance "what time is it" \
    --output datetime_fixture.json
```

| Flag | Default | Description |
|------|---------|-------------|
| `--skill-id` | none | OPM skill IDs to load (repeatable). |
| `--utterance` | **required** | User utterance text. |
| `--output` | **required** | Output fixture JSON path. |
| `--lang` | `en-US` | Language tag. |
| `--pipeline` | None | Comma-separated pipeline stage IDs. |
| `--timeout` | `20.0` | Capture timeout in seconds. |
| `--live` | False | Use live OVOS instance via `RemoteRecorder`. |
| `--bus-url` | `ws://localhost:8181/core` | MessageBus URL (only for `--live`). |

---

### `ovoscope run`: Replay a fixture

Replays a saved fixture file and exits with code 1 on failure, in
`cli.py:cmd_run`.

```bash
ovoscope run test/fixtures/hello.json
ovoscope run test/fixtures/hello.json --verbose --timeout 30
```

| Flag | Default | Description |
|------|---------|-------------|
| `fixture` | **required** | Path to fixture JSON file. |
| `--verbose` | False | Print failure details. |
| `--timeout` | `30.0` | Execution timeout in seconds. |

---

### `ovoscope diff`: Compare two fixtures

Compares two fixture files and prints a colored report, in
`diff.py:diff_fixtures` and `cli.py:cmd_diff`.

```bash
ovoscope diff expected.json actual.json
ovoscope diff expected.json actual.json --no-color
```

Exits 0 if identical, 1 if differences are found.

| Flag | Default | Description |
|------|---------|-------------|
| `expected` | **required** | Reference fixture path. |
| `actual` | **required** | Fixture to compare against reference. |
| `--no-color` | False | Disable ANSI color codes. |
| `--include-context` | False | Include `context` fields in the comparison. By default context is ignored because it contains ephemeral routing metadata (`source`, `destination`, `session`) that varies between runs. Pass `--include-context` when you specifically want to assert routing behaviour. |

---

### `ovoscope validate`: Schema-validate fixtures

Validates one or more fixture files against the expected schema, in
`cli.py:cmd_validate`.

```bash
ovoscope validate test/fixtures/*.json
```

Uses `pydantic_helpers.validate_fixture` when available (requires
`pip install ovoscope[pydantic]`); falls back to basic JSON structure
validation (checks required top-level keys and that `expected_messages`
is a list) when the `pydantic` extra is not installed.

---

### `ovoscope coverage`: Ecosystem coverage scan

Scans a workspace root for OVOS plugin repos and reports E2E test coverage, in
`coverage.py:scan_workspace` and `cli.py:cmd_coverage`.

```bash
ovoscope coverage "OpenVoiceOS Workspace/" --format table
ovoscope coverage "OpenVoiceOS Workspace/" --format json
```

| Flag | Default | Description |
|------|---------|-------------|
| `workspace` | **required** | Workspace root directory. |
| `--format` | `table` | Output format: `table` or `json`. |

---

### `ovoscope bus-coverage` — Bus handler/emitter coverage

Runs every fixture found under a directory (or a single fixture file), and
reports which bus message types each skill actually listens for and emits,
merged across all fixtures — `cli.py:cmd_bus_coverage`.

```bash
ovoscope bus-coverage test/fixtures/
ovoscope bus-coverage test/fixtures/hello.json --format json
ovoscope bus-coverage test/fixtures/ --skill-id ovos-skill-hello-world.openvoiceos --verbose
```

| Flag | Default | Description |
|------|---------|-------------|
| `test_dir` | **required** | Directory of fixture JSON files, or a single fixture file. |
| `--skill-id` | None | Only report on fixtures that include this skill_id. |
| `--format` | `table` | Output format: `table` or `json`. |
| `--verbose` / `-v` | False | Print per-message-type detail rows. |

Fixtures that fail to load or time out booting `MiniCroft` are skipped and
counted; the run still reports coverage for the fixtures that succeeded.

---

## `ovoscope-setup` — Install the skill into AI coding assistants

`ovoscope-setup` is a separate console script (`setup_skill.py`) that installs
the ovoscope Claude Code / Gemini CLI skill — `SKILL.md`, docs, and `FAQ.md` —
downloaded from GitHub at install time.

```bash
ovoscope-setup                     # auto-detect and install all
ovoscope-setup --claude            # Claude Code only
ovoscope-setup --gemini            # Gemini CLI only (project-level)
ovoscope-setup --gemini --path /my/workspace
ovoscope-setup --list              # show detected tools without installing
ovoscope-setup --no-docs           # skip docs download (offline / CI)
ovoscope-setup --uninstall --claude
```

| Flag | Default | Description |
|------|---------|-------------|
| `--claude` | False | Install for Claude Code (`~/.claude/skills/ovoscope/`). |
| `--gemini` | False | Install for Gemini CLI (`<path>/.gemini/skills/ovoscope/`). Project-level. |
| `--path` | current directory | Project root for the Gemini install. |
| `--list` | False | Show which tools are detected on `PATH` without installing anything. |
| `--no-docs` | False | Skip downloading documentation from GitHub (offline / CI). |
| `--uninstall` | False | Remove the skill instead of installing it. |

With no explicit `--claude`/`--gemini` flag, the tool auto-detects which of
`claude`/`gemini` are on `PATH` and installs for those.

---

### `ovoscope golden`: Golden-utterance rows on a real intent service

Runs a skill's `golden_utterances*.jsonl` rows through one `MiniCroft` per
locale and reads the fired intent back from the bus (`cli.py:cmd_golden`).
The loaded skill must come from `--checkout`, and every utterance carries
its row's `lang`.

```bash
ovoscope golden --rows 'test/end2end/golden_utterances_*.jsonl' \
    --skill ovos-skill-parrot.openvoiceos --checkout . --out golden-results
ovoscope golden --rows 'test/end2end/*.jsonl' --skill my-skill.openvoiceos \
    --pipeline m2v-prototype
```

| Flag | Default | Description |
|------|---------|-------------|
| `--rows` | **required** | Glob(s) of `golden_utterances*.jsonl` files. |
| `--skill` | **required** | The skill id (its entry point name). |
| `--checkout` | `.` | The checkout the loaded skill must come from. |
| `--locales` | all | Comma-separated lang list to run. |
| `--pipeline` | `repo` | A preset, or comma-separated pipeline plugin ids. |
| `--out` | None | Directory for `scoreboard.json` and `predictions.jsonl`. |
| `--timeout` | `20` | Seconds to wait per utterance. |
| `--processes` | `auto` | `auto`: one process per locale for the m2v presets, one process for the whole run otherwise. `per-locale`: always one process per locale. `single`: always one process. |

`--pipeline` presets:

| Preset | Boots |
|--------|-------|
| `repo` | The checkout's own list, `[tool.ovoscope] pipeline` in its `pyproject.toml`. When the checkout declares none, MiniCroft's lean default (stop, converse, adapt, padatious, padacioso, fallback). |
| `m2v-prototype` | Prototype mode alone, its low stage only (`M2V_PROTOTYPE_PIPELINE`), on the published model `OpenVoiceOS/ovos-m2v-intents-multilingual`. Every label the skill registers is served from its own `.intent` files; no classifier, no label mask. |
| `m2v-dual` | The classifier and prototype mode side by side (`M2V_DUAL_PIPELINE`) on the published model, prototype first at every tier, the classifier's label list masked from the prototype stage. |

Both m2v presets boot through `get_m2v_minicroft`, so the model, the label
mask and the tier order are the one implementation the m2v tests use. The
model is loaded before the first row is fired. A preset that cannot boot
here (plugin not installed, model not reachable) exits 5 and prints the
reason. A preset stands alone: it cannot be mixed with plugin ids.

```toml
# pyproject.toml of a skill: what the repo preset boots
[tool.ovoscope]
pipeline = [
  "ovos-padatious-pipeline-plugin-high",
  "ovos-padacioso-pipeline-plugin-high",
  "ovos-padacioso-pipeline-plugin-medium",
  "ovos-padacioso-pipeline-plugin-low",
]
```

### One process per locale

An m2v boot holds its model in memory, and `MiniCroft.stop()` does not give
that memory back. A 16-locale `m2v-dual` run in one process was killed for
memory at locale 5, so the first published dual number came from 16
processes run by hand. The runner now starts those processes itself: under
an m2v preset each locale boots in a fresh interpreter, which the operating
system reclaims in full at exit, and one command measures the whole corpus.
`--processes single` keeps the old one-process behaviour, and
`--processes per-locale` uses one process per locale for any pipeline.

Each worker is bound in time: 900 seconds for the boot plus the locale's
row count times `--timeout`. A worker that passes the bound is killed, and
the run exits 5 naming the locale. `OVOSCOPE_WORKER_TIMEOUT` sets the bound
in seconds instead. A worker that writes no result file, or a file that
cannot be read because the process was killed while it wrote, also exits 5
with the child's return code in the message.

`OVOSCOPE_GOLDEN_FACTORY` is a test hook. It names a `module:callable` that
the worker imports to build a stand-in MiniCroft factory, so a test can
drive the per-locale path without the real boot. A deployment never sets
it, and it grants nothing new: whoever can set it can already set
`PYTHONPATH` for the same interpreter.

The scoreboard records `preset` and `pipeline` beside the counts.

A machine-drafted row that misses is a coverage gap only when the name it
expects is a resource the skill ships for that row's locale. A row that
names a resource nobody ships is a defect in the row, and it stays a miss
that says which name is missing.
A row that `ovoscope generate` wrote (`"source": "generated"`) is never a
coverage gap: its sentence is a sample of the skill's own template, so a miss
is a failure.

The runner reads the resource names from the skill's own tree alone. The tree
is `<root>/locale/<lang>` **and every directory below it**, which is how the
loader reads it: OVOS-INTENT-2 §2 lets a skill author group resources in
subdirectories of the language directory, and the names those subdirectories
carry mean nothing. `<root>` is the directory the loaded skill
READS its resources from: its `res_dir`, which is the directory the skill
class came from unless the skill was built with `resources_dir=`. A skill that
sets `resources_dir` keeps its locale tree there and its `root_dir` holds
none, so the runner follows `res_dir`. That directory gets the same two checks
as the root: a `resources_dir` outside `--checkout`, or one under a
`site-packages`, `dist-packages`, `.venv` or `venv` directory inside it, is
refused with exit 3. The names in such a tree cannot be shown to be this
checkout's own source, and reading them lets a gold row that names a resource
this checkout does not ship pass. Nothing under
a sibling directory of `<root>` belongs to the skill, so a `.venv`, a vendored
second skill under the checkout, and a second skill sitting beside this one all
answer for that skill and never for this one.

Where the runner cannot tell which directory the loaded class came from it
widens the search to every package directory beside `<root>` rather than
narrowing it, because over-reading makes a wrong gold row pass while
under-reading makes a right one fail. It logs a warning naming the skill
whenever it does, so a run that read a neighbour's tree says so.

A label the run fired is proof the name is real, for the locale that fired
it alone. An Adapt intent built in code ships no resource file.

Exit codes: 0 every row matched; 1 a miss; 2 no row loaded; 3 the skill did
not load from `--checkout`, or reads its resources from outside it; 4 every
row was `needs_manual`; 5 the run could
not boot; 6 every measured row was a coverage gap. Exit 5 covers every boot
path: the preset check before the run, and the boot itself, with or without
a preset. A boot failure is never exit 1, because exit 1 is a corpus miss
and a failed boot measured nothing. Exit 6 is not exit 4: exit 4 says the
corpus is empty of measurable rows, and exit 6 says the rows were measured
and each one waits for a native speaker. The `COVERAGE GAP` lines name
them.

---

### `ovoscope generate`: Golden rows drafted from a skill's templates

Most skills ship no golden file, but every skill that registers Padatious
intents already says what it was trained on. `generate` reads the checkout's
`locale/<lang>/*.intent` and `*.entity` files and writes rows that
`ovoscope golden` runs, so a skill without a golden file can still be tested
(`cli.py:cmd_generate`, `ovoscope/generate.py`).

```bash
ovoscope generate --skill ovos-skill-hello-world.openvoiceos --checkout . \
    --lang en-us --out generated_en-US.jsonl
ovoscope golden --rows generated_en-US.jsonl \
    --skill ovos-skill-hello-world.openvoiceos --checkout .

# the same sentences as editable intent-case files
ovoscope generate --skill my-skill.openvoiceos --format intent-cases \
    --out test/end2end/cases
```

| Flag | Default | Description |
|------|---------|-------------|
| `--skill` | **required** | The skill id every row carries (its entry point name). |
| `--checkout` | `.` | The checkout to read `locale/` from. |
| `--lang` | all | Language to draft for; repeat or comma-separate. |
| `--out` | stdout | The `.jsonl` file, or the cases directory for `--format intent-cases`. |
| `--format` | `golden` | `golden`: `golden_utterances*.jsonl` rows. `intent-cases`: `<out>/<lang>/<Intent>.intent.test` files. |
| `--max-per-intent` | `10` | Most rows per intent and language. |
| `--slot` | None | `NAME=VALUE` for a slot with no `.entity` file; repeatable. |
| `--report` | None | JSON file with rows per intent, skipped templates and warnings. |
| `--force` | off | Overwrite existing output files. |

**How a row is made.** `ovos_spec_tools.inline_keywords` and `expand`
(OVOS-INTENT-1) expand each template line, and
`ovos_utils.bracket_expansion.expand_slots` fills its slots. A slot takes its
values from its `.entity` file, then from `--slot`, then from a small table of
defaults (by the slot's declared type, then its name: `{number}` 10,
`{location}` london, ...). Free-text slots such as `{query}` have no default:
give one with `--slot`.

**What is skipped.** A template is skipped exactly when ovos-workshop 9.x
drops it, that is when `expand` raises `MalformedTemplate`: adjacent slots,
an empty sample, a slot-only line. Also skipped: a slot-only *sample* (`{x}`
from `{x} [please]`), and a sample whose slot nothing fills. Each skip is
printed to stderr and listed in `--report` with a stable reason id
(`adjacent-slots`, `empty-sample`, `slot-only`, `slot-only-sample`,
`unfilled-slot`, `malformed`). A single-branch group `(word)` is not
skipped: ovos-spec-tools folds it to the bare word and ovos-workshop
registers it, so its rows are generated and the template is reported as a
`single-branch-group` warning.

**The cap.** Templates can expand to thousands of sentences, so each intent
gets at most `--max-per-intent` rows. Templates take turns: every template
line gives one row before any gives a second, because the bugs this finds are
per line (a line ending in a slot, a line another skill steals). Entity values
are spread evenly over the value set. The same checkout always gives the same
rows in the same order.

**Generated is not golden.** Every row carries `"source": "generated"` and
`"machine_generated": true`, plus the `template`, `source_file` and
`slot_sources` it came from; `load_golden_rows` keeps these in
`GoldenRow.provenance`. Intent-case files, which have no per-line fields,
open with a comment saying the same. Padatious was trained on exactly these
sentences, so a pass proves the intent is reachable: it registered, no other
skill or pipeline stage took the sentence, and the handler ran. A generated
row that misses is a failure, not a coverage gap: `ovoscope golden` exits 1.
It does not
prove the skill understands other phrasings; that still needs hand-written
golden rows. Keep the two apart in reports.

`--format intent-cases` never overwrites an existing case file without
`--force`, since it may hold hand-written cases.

**Languages.** Without `--lang`, every directory under `locale/` whose name
has the shape of a language tag is a language. A directory such as
`__pycache__` is not.

**Repeated and absent languages.** A language given more than once, in any
spelling (`--lang en-us --lang en-US`, or `--lang en-us,en-US`), is read one
time under the first spelling. A requested language with no directory under
`locale/` gives one stderr line, `WARNING: no locale directory for <lang> in
<checkout>`, and `--report` lists it under `missing_langs`, one time under the
first spelling given (`zz-ZZ` and `zz-zz` count as one). The other requested
languages still generate. A checkout with no `locale/` directory gives the one
line `WARNING: no locale directory in <checkout>`, and `missing_langs` lists
every requested language. Without `--lang`, `missing_langs` is an empty list. A
`--checkout` that is not a directory stops the run with `ERROR: checkout not
found: <path>` before any read.

**Paths and options.** `--max-per-intent` takes an integer of at least 1;
`argparse` refuses any other value with a usage error. `--out` and `--report`
create their missing parent directories. When a parent directory cannot be
made, or the file cannot be opened, the run stops with one `ERROR:` line that
names the path. A `.intent`, `.entity` or `.voc` file that is not UTF-8 text
also stops the run with one `ERROR:` line that names the file, and no output
file is written. `generate` reads no other kind of locale file.

Exit codes: 0 rows written; 1 an `ERROR:` line (a checkout that is not a
directory, a locale file that is not UTF-8 text, or an output path that cannot
be written); 2 no rows (no `.intent` templates for the languages, a language or
`locale/` directory that is absent, or every template skipped) or a usage error; 3 an output file exists and `--force` was not
given.

---

### `ovoscope known-misroutes`: The requests that m2v routes wrong

Runs an end2end suite that records its routes in `ovoscope.routing.TALLY`, and
writes the requests that go wrong. The suite then fails on every other misroute.
See [the list of known misroutes](m2v-routing.md#the-list-of-known-misroutes).

```bash
ovoscope known-misroutes test/end2end \
    --runs 5 \
    --output test/end2end/known_misroutes.json \
    --issue OpenVoiceOS/ovos-skill-weather#123
```

Each row needs an issue that plans its repair. `--issue` gives one issue to
every new row, and a row of the old list keeps its own. Without `--issue` the
command does not write a new row: it prints the new rows, so that you can open
the issues first.

Give options for pytest in one string, such as `--pytest-args='-n 4'`. A request that goes wrong in some of the runs
only is listed as `unstable`. The command compares the new list with the old
file at `--output`, and prints each row that it adds or removes.

Exit codes: 0 list written; 1 a new row has no issue and is not on the list, a
row names an issue that is closed or does not exist, or no list is written
because a test failed, the suite made no routing check or the old list cannot be
read.

`ovoscope known-misroutes --check-issues [LIST]` runs no test. It reads the list
(default `test/end2end/known_misroutes.json`) and asks GitHub for each issue. See
[the check of the issues](m2v-routing.md#the-check-of-the-issues).

Exit codes with `--check-issues`: 0 no closed or missing issue was found; 1 a row
names an issue that is closed or does not exist; 2 the list cannot be read. When
GitHub gives no answer, the command prints a warning with the number of rows that
it did not check, and the exit code is 0.

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success / no differences / all valid |
| 1 | Failure / differences found / validation error |

---
[← Usage Guide](usage-guide.md) · [Home](../README.md) · [CI Integration →](ci-integration.md)
