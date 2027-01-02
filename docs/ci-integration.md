# CI integration

<!-- agent-hint
covers: the reusable GitHub Actions workflow that runs ovoscope tests, its inputs, the test layout
source: ovoscope/__init__.py, ovoscope/pytest_plugin.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: cli.md
-->

OpenVoiceOS has a reusable workflow that runs the ovoscope tests of a skill on GitHub Actions.
The file is `.github/workflows/ovoscope.yml` in [`OpenVoiceOS/gh-automations`](https://github.com/OpenVoiceOS/gh-automations).

## Caller workflow

```yaml
name: Ovoscope Tests
on:
  pull_request:
    branches: [dev]
  workflow_dispatch:

jobs:
  ovoscope:
    uses: OpenVoiceOS/gh-automations/.github/workflows/ovoscope.yml@dev
    with:
      test_path: test/end2end/
      require_adapt: false
```

The test extra of the package must install ovoscope. For example, in `pyproject.toml`:

```toml
[project.optional-dependencies]
test = ["ovoscope>=1.17.0a1"]
```

## Inputs

The workflow file holds the full list of inputs and their effects. These are the common inputs.

| Input | Default | Effect |
| :--- | :--- | :--- |
| `test_path` | `test/end2end/` | The path that pytest runs |
| `install_extras` | `test` | The extras to install. They must include ovoscope |
| `python_version` | `3.11` | Python version of the job |
| `test_timeout` | `600` | Seconds for one test before pytest-timeout stops it |
| `timeout_minutes` | `30` | Time limit of the job |
| `pytest_workers` | `2` | pytest-xdist workers. `0` runs the tests one after the other |
| `require_adapt` | `false` | Install the Adapt pipeline and fail when it cannot install |
| `require_padatious` | `false` | The same for Padatious |
| `require_m2v` | `false` | The same for model2vec |
| `pre_release` | `false` | Install the latest prerelease of ovoscope and of the required pipelines |
| `bus_coverage` | `true` | Run pytest with [`--ovoscope-bus-cov`](bus-coverage.md) |
| `pr_comment` | `true` | Put the results in the checks comment of the pull request |
| `intent_cache` | `true` | Keep the Padatious intent cache between runs |

The first test that boots a `MiniCroft` also trains Padatious. Keep `test_timeout` above that time.

## Test layout

```text
my-skill/
  test/
    end2end/
      test_intents.py
      known_misroutes.json     # optional, see m2v-routing.md
      cases/en-US/*.test       # optional, see intent-cases.md
    fixtures/
      *.json                   # recorded fixtures
```

[Intent case files](intent-cases.md) and the [model2vec routing checks](m2v-routing.md) have their own gates.
The [pytest options](cli.md#pytest-options) set the accuracy gate.

## Replay fixtures in a test

```python
from pathlib import Path

import pytest
from ovoscope import End2EndTest

FIXTURES = sorted(Path(__file__).parent.parent.glob("fixtures/*.json"))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture(path):
    End2EndTest.from_path(str(path)).execute(timeout=30)
```

A recorded fixture compares values that change on each run.
Set `"test_msg_context": false` in such a file ([issue 279](https://github.com/OpenVoiceOS/ovoscope/issues/279)).

---

[← Prev](cli.md) · [Home](index.md) · [Next →](minicroft.md)
