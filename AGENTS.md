# Agent notes for ovoscope

`ovoscope` is a test harness for OpenVoiceOS skills and plugins. It runs the OVOS message bus in the test process.

## Map

| Path | Content |
| :--- | :--- |
| `ovoscope/__init__.py` | `MiniCroft`, `CaptureSession`, `End2EndTest`, `GUICaptureSession` |
| `ovoscope/cli.py`, `ovoscope/pytest_plugin.py` | CLI subcommands, pytest options and fixtures |
| `ovoscope/golden*.py`, `generate.py`, `routing.py` | Golden utterance suites |
| `ovoscope/intent_cases.py`, `e2e.py`, `pipeline.py` | Intent and pipeline tests |
| `ovoscope/audio.py`, `media*.py`, `ocp.py`, `phal.py` | Audio, media, OCP and PHAL harnesses |
| `ovoscope/listener.py`, `*_listener.py`, `voice_loop.py`, `wakeword_probe.py` | Listener harnesses |
| `ovoscope/bus_coverage.py`, `coverage.py`, `diff.py`, `remote_recorder.py` | Reports and recording |
| `ovoscope/setup_skill.py` | The `ovoscope-setup` script |
| `test/unittests/` | The unit tests |
| `docs/` | The documentation. Start at `docs/index.md` |
| `scripts/count_e2e_tests.py` | Counts end-to-end tests |

## Commands

The workflow `.github/workflows/build-tests.yml` installs the `test` extra and runs the tests.
`coverage.yml` runs the same tests with coverage.

```bash
uv pip install --python .venv/bin/python --prerelease=allow -e '.[test]'
.venv/bin/pytest test/unittests/
```

`.github/workflows/lint.yml` runs `ruff`.

```bash
ruff check
```

Check the documentation tables against the source.

```bash
python3 docs/check_examples.py
```

## Rules

- `test/unittests/test_media_fakes.py` runs the two `python` blocks of `docs/media-fakes.md`. Keep exactly two.
- `test/unittests/test_media_backend.py` runs the first `python` block of `docs/media-backend-conformance.md`.
- `ovoscope/setup_skill.py` downloads files of `docs/` by name. Keep those file names.
- `pytest` uses a timeout of 60 seconds for each test (`pyproject.toml`).
- The release workflow sets `ovoscope/version.py`. Do not edit it.
