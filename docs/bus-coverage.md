# Bus coverage

<!-- agent-hint
covers: ovoscope.bus_coverage, the report columns, the pytest options and the CLI command
source: ovoscope/bus_coverage.py, ovoscope/__init__.py, ovoscope/pytest_plugin.py
generated: no
verify: python3 docs/check_examples.py
see: cli.md, end2end-test.md
-->

Bus coverage tells which message handlers the tests reached, and which messages they checked.
Line coverage counts code. Bus coverage counts message types.

## Turn it on

For a whole `pytest` run, give the option. See [cli.md](cli.md) for all the options.

```bash
pytest test/end2end/ --ovoscope-bus-cov --ovoscope-bus-cov-verbose
```

For one test, set `track_bus_coverage=True` on an `End2EndTest`, and read `bus_coverage_report` after `execute()`.

To measure a folder of fixture files without `pytest`, use the CLI.

```bash
ovoscope bus-coverage test/end2end/ --verbose
```

## The report

The table has one row for each skill or component, and a `TOTAL` row.

| Column | Count | Out of |
| :--- | :--- | :--- |
| `Listeners` | Registered types that were sent | Types that have a handler |
| `Observed` | Types that the skill sent | Types in the sent and expected messages |
| `Asserted` | Types in `expected_messages` | Types in the sent and expected messages |

A count of sends is for each message type, for all skills together.
A message belongs to a skill when its context has `skill_id`. Other messages go to the row `__core__`.
An expected message with no `skill_id` is different. It goes to the first row that sent the same type,
and to `__core__` when no row sent that type.
The `MiniCroft` object appears as `SkillManager`.

`--ovoscope-bus-cov-include` and `--ovoscope-bus-cov-exclude` take a regular expression on the row name.
An example of an exclude value is `^Thread-|^intents$|^skills$|^__core__$`.

## Use the report in code

`BusCoverageReport.skills` holds one `SkillBusCoverage` for each row.

<!-- check: members bus_coverage:SkillBusCoverage -->

| Attribute | Meaning |
| :--- | :--- |
| `skill_id` | The row name |
| `listeners` | One entry for each registered type |
| `emitters` | One entry for each sent or expected type |

The properties `listener_coverage_pct`, `observed_emitter_pct` and `asserted_emitter_pct` give percentages.
`BusCoverageReport.filter(include, exclude)`, `print_report(verbose)` and `to_json()` work on the whole report.

## How the data comes

`ovoscope` wraps `on`, `once` and `emit` of `FakeBus` at import. The wrappers record only when global coverage is on.
A pytest run then also lists the types that got a handler before the test, for example during the start of `MiniCroft`.
It does not count the messages of that start.
The `add_event` and `bind` methods of `OVOSSkill` give the handlers their skill id.

---

[← Prev](gui-testing.md) · [Home](index.md) · [Next →](index.md)
