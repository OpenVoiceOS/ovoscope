# OvoScope documentation

<!-- agent-hint
covers: entry page, the test flow, the reading order of all pages
source: ovoscope/__init__.py, ovoscope/pytest_plugin.py
generated: no
verify: python3 docs/check_examples.py
see: usage-guide.md
-->

OvoScope tests OpenVoiceOS skills and plugins from end to end. A test runs OVOS Core in its own process on a `FakeBus`.

## One test, four steps

```text
source Message  -->  MiniCroft (skill manager and intent service on a FakeBus)
                                        |
assertions      <--  captured Messages (ends at the end-of-utterance message)
```

## Install

```bash
uv pip install --prerelease=allow ovoscope
```

The pages describe prereleases of ovoscope. The stable release on PyPI is older and does not have all of these features.

## Quickstart

The package registers a pytest fixture with the name `minicroft`. The fixture loads the skills in the class attribute `skill_ids`.
Install the skill first: `uv pip install --prerelease=allow ovos-skill-hello-world`.

```python
from ovos_bus_client.message import Message
from ovoscope import CaptureSession


class TestHelloWorld:
    skill_ids = ["ovos-skill-hello-world.openvoiceos"]

    def test_the_utterance_ends(self, minicroft):
        utterance = Message("recognizer_loop:utterance",
                            {"utterances": ["hello world"], "lang": "en-US"})
        capture = CaptureSession(minicroft)

        assert capture.capture(utterance, timeout=20)
        types = [m.msg_type for m in capture.finish()]
        assert "ovos.utterance.handled" in types
```

## Pages in reading order

| Page | Contents |
| :--- | :--- |
| [Usage guide](usage-guide.md) | Test patterns for skills, from a matched intent to a failure |
| [CLI and pytest plugin](cli.md) | The `ovoscope` subcommands, `ovoscope-setup` and the pytest options |
| [CI integration](ci-integration.md) | The reusable GitHub Actions workflow of `gh-automations` |
| [MiniCroft](minicroft.md) | The in-process OVOS Core and its pipeline lists |
| [CaptureSession](capture-session.md) | How the harness records messages and when it stops |
| [End2EndTest](end2end-test.md) | All fields and methods of the declarative test |
| [PipelineHarness](pipeline.md) | A harness for one pipeline with no skill |
| [E2EPipelineHarness](e2e-pipeline-harness.md) | Intent registration and matching with raw bus messages |
| [Intent case files](intent-cases.md) | Tests from `.intent.test` files |
| [model2vec routing checks](m2v-routing.md) | Golden rows against the model2vec pipeline, with a gate |
| [Multi-engine benchmark](multi-engine-golden.md) | Several intent engines on the same golden rows |
| [Typed messages](pydantic-integration.md) | The bridge to `ovos-pydantic-models` |
| [Audio, speech and playback](audio-testing.md) | TTS, playback and `ovos-audio` harnesses |
| [Media player](media-testing.md) | The `ovos-media` player harness |
| [Media providers](media-provider-testing.md) | The harness for media provider plugins |
| [Media backend conformance](media-backend-conformance.md) | The checks that a media backend plugin must pass |
| [Media fakes](media-fakes.md) | Fake players for backend tests |
| [OCP](ocp.md) | Helpers for tests of OCP messages |
| [PHAL](phal.md) | A harness for PHAL plugins |
| [Listener, wake word and VAD](listener.md) | Audio input tests |
| [Voice loop](voice-loop.md) | Voice loop harnesses and the wake word verifier gate |
| [GUI](gui-testing.md) | Assertions on GUI messages |
| [Bus coverage](bus-coverage.md) | Which bus handlers the tests reach |

## Manual

The [OVOS technical manual](https://openvoiceos.github.io/beta-technical-manual/ovoscope-overview/) has a chapter about OvoScope.
