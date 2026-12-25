# PipelineHarness

<!-- agent-hint
covers: ovoscope.pipeline, the harness for a pipeline with no skill, and its limit
source: ovoscope/pipeline.py
generated: no
verify: python3 docs/check_examples.py
see: e2e-pipeline-harness.md
-->

`ovoscope.pipeline.PipelineHarness` boots a `MiniCroft` with a list of pipeline stages and no skill.
It checks that an utterance does not match.

```python
from ovoscope.pipeline import PipelineHarness

with PipelineHarness(pipeline=["ovos-adapt-pipeline-plugin-high"]) as harness:
    harness.assert_no_match("garbled nonsense xyz 123")
```

The stage ids are the ids of `session.pipeline`, with a `-high`, `-medium` or `-low` suffix where the plugin has one.

## Limit of the match check

`match`, `match_result` and `assert_matches` wait for the topic `intent.service.skills.activated`.
ovos-core does not send that topic for an intent match, so these methods do not see a match.
To assert a match, use [`E2EPipelineHarness`](e2e-pipeline-harness.md) or [`End2EndTest`](end2end-test.md).

## Arguments

<!-- check: params pipeline:PipelineHarness -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `pipeline` | `None` | Stage ids. With `None`, the harness does not change the pipeline |
| `pipeline_config` | `None` | The harness stores it and does not pass it to `MiniCroft` |
| `lang` | `en-US` | Language of the utterances |
| `modernize` | `True` | Passed to `MiniCroft` |
| `emit_legacy` | `True` | Passed to `MiniCroft` |

Use the harness as a context manager. It stops the `MiniCroft` at the end.

## Methods

<!-- check: members pipeline:PipelineHarness -->

| Method | Effect |
| :--- | :--- |
| `assert_no_match(utterance, timeout=2.0)` | Pass when the pipeline reports an intent failure. Raise `AssertionError` on a match or on no answer |
| `match_result(utterance, timeout=5.0)` | Return a `MatchResult` |
| `match(utterance, timeout=5.0)` | Return the matched message, or `None` |
| `assert_matches(utterance, intent_type=None, timeout=5.0)` | Require a match, and `intent_type` in the message type |

`MatchResult.outcome` is `matched`, `no_match` or `timeout`.
A `timeout` means that the pipeline gave no answer. It is not the same as `no_match`.

---

[← Prev](end2end-test.md) · [Home](index.md) · [Next →](e2e-pipeline-harness.md)
