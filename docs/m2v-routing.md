# model2vec routing checks

<!-- agent-hint
covers: ovoscope.routing, the routing rate gate and the list of known misroutes
source: ovoscope/routing.py, ovoscope/pytest_plugin.py, ovoscope/cli.py
generated: no
verify: python3 docs/check_examples.py
see: cli.md, minicroft.md
-->

`ovoscope.routing` runs the end2end suite of a skill on the model2vec prototype pipeline.
It fails the session when too many requests go to a wrong intent.

## Two gates

The prototype pipeline builds its intent prototypes at boot from the skill's own `.intent` files, embedded with the published model `OpenVoiceOS/ovos-m2v-intents-multilingual`. It routes some requests to a wrong intent, so a suite needs a way to live with known misroutes. The tally keeps two things apart:

- whether m2v routed the request, which the session gates;
- whether the skill did the right thing once routed, which each test still asserts.

There are two gates on the routes, and a suite can use both:

- The [routing rate](#the-rate) limits how many requests go wrong. It does not say which ones, so a request that breaks stays unseen while the rate is above the minimum.
- The [list of known misroutes](#the-list-of-known-misroutes) names each request that goes wrong. One new misroute fails the run.

## Boot

```python
from ovoscope.routing import PIPELINE, TALLY, get_prototype_minicroft

minicroft = get_prototype_minicroft(["my-skill.author"], lang="en-US")
```

`get_prototype_minicroft` calls `get_m2v_minicroft` with the published model and `classifier=False`, then loads the models before the first request. Other keyword arguments, such as `extra_pipelines` or `max_wait`, go to `get_minicroft`. `PIPELINE` is the prototype tier list, for a test that sets `session.pipeline`.

When the model does not load, `get_prototype_minicroft` raises `ovoscope.golden_minicroft.ModelNotLoaded`. The pytest plugin then stops the run, and the message names the model and the error. No request counts as a misroute.

## Record each routed request

```python
TALLY.assert_routed(utterance, "my-skill.author:my_intent", fired_types)
TALLY.assert_not_routed(utterance, ["my-skill.author:my_intent"], fired_types)
```

`fired_types` are the message types the request put on the bus. Each argument can be one topic string or a collection of topics. A topic with or without the `.intent` suffix matches both forms, because older ovos-workshop releases add the suffix.

When the request reaches its intent, the call returns and the test continues with its behaviour assertions. When m2v routes it elsewhere, the call raises `unittest.SkipTest`, and the skip reason names the intents it got. With a list of known misroutes, a request that is not on the list fails its test instead.

The rate is the expected routes reached, divided by those plus every misroute. A negative check that nothing claimed is not counted. A forbidden intent that fires is a misroute. A boot that routes nothing therefore cannot pass on negative checks.

Write each expected intent by the handler the test then checks. When only one handler does what the test asserts, expect only that intent. A broader set turns a misroute into a behaviour failure instead of a counted miss.

## The rate

At the end of the session the ovoscope pytest plugin prints the rate and every miss. It sets a non-zero exit status when the rate is below `ovoscope_min_routing_rate`. The default is 0.8. The value must be a number from 0 to 1, or the run stops with a usage error. A skill adds its own value to its existing pytest configuration:

```toml
[tool.pytest.ini_options]
ovoscope_min_routing_rate = 0.75
```

A session that records no check is not gated. Under `pytest-xdist` each worker hands its checks to the controller, which gates the whole run.

## The list of known misroutes

The list is a debt with a plan. It is not a list of accepted exceptions. Each row names the issue that plans its repair, because a row without a plan stays for ever and the list only grows. One issue can cover several rows with the same cause.

`ovoscope known-misroutes` runs the suite five times, each time in a new process, and writes the requests that go wrong:

```bash
ovoscope known-misroutes test/end2end --output test/end2end/known_misroutes.json
```

The command does not write a new row without an issue. It prints the new rows and ends with exit code 1. Open an issue for each cause, then add the rows to the file by hand, or give all of them one issue with `--issue`. A row in the file:

```json
{
  "test": "test/end2end/test_routes.py::test_row[en-US-will it rain]",
  "utterance": "will it rain",
  "issue": "OpenVoiceOS/ovos-skill-weather#123"
}
```

`issue` is `owner/repo#number` or the URL of a GitHub issue. A row without it stops the run with a usage error that names the row.

Name the list in the pytest configuration, as a path from the pytest rootdir:

```toml
[tool.pytest.ini_options]
ovoscope_known_misroutes = "test/end2end/known_misroutes.json"
```

A suite without this value has no list, and only the rate gates it. With the value, the list is strict in both directions:

| Request | Not on the list | On the list |
|---|---|---|
| routes right | passes | fails the session |
| routes wrong | fails its test | skips its test |

A listed test that the suite does not have also fails the session. A run with `-k` or `--lf` checks only the requests that it runs. A list that is absent or cannot be read stops the run with a usage error.

The key of a request is its pytest node id and its utterance. Give each parametrized row an id made of its locale and its utterance. A positional id such as `row12` changes when a row is added before it.

The command keeps a request that goes wrong in some runs only under `unstable`. Neither result of an unstable request fails a run. Look for the cause before you commit one, because the prototype pipeline gives the same route on each boot when the locale files and the package versions are the same. The command writes no list when a test fails, because that test can stop before its routing check.

The command prints each row that it adds to the old list or removes from it.

### The check of the issues

A row must name an open issue. A closed issue means that the repair did not reach the request, or that the issue was closed too early. An issue that does not exist plans nothing.

```bash
ovoscope known-misroutes --check-issues test/end2end/known_misroutes.json
```

| What GitHub says | Result |
|---|---|
| each issue is open | exit code 0 |
| an issue is closed, is absent or is a pull request | exit code 1, and the command names the rows |
| no answer: no network, a rate limit or a bad token | a warning with the number of rows that were not checked, exit code 0 |

A private issue that the token cannot see counts as absent.

The run of the tests does not ask GitHub, so the test step of a pull request needs no token. The check reads the list and nothing else of the repository. Run it in a separate CI job, with a released ovoscope and the installed `ovoscope` command. `GH_TOKEN` or `GITHUB_TOKEN` raises the rate limit, and read access is enough.

The command that writes the list does the same check at its end.

### When the engine changes

The list holds the versions of `ovos-m2v-pipeline` and `model2vec` that it was written with. A release of the engine can move a route when no file of the skill changed. The summary then names both sets of versions. Read the changed requests, then write the list again.

---

[← Prev](intent-cases.md) · [Home](index.md) · [Next →](multi-engine-golden.md)
