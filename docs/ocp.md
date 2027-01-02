# OCP

<!-- agent-hint
covers: ovoscope.ocp, assertions on OCP search results, and the limit of OCPTest
source: ovoscope/ocp.py
generated: no
verify: python3 docs/check_examples.py
see: media-provider-testing.md, media-testing.md
-->

`ovoscope.ocp` checks the search messages of OCP (OVOS Common Play).
It is for OCP search skills. [Media providers](media-provider-testing.md) replace these skills.

## Check the results of a search

Start a `MiniCroft` with the OCP pipeline, record the messages and check them.
The pipeline plugin of OCP, `ovos-ocp-pipeline-plugin`, must be installed.

```python
from ovos_bus_client.message import Message

from ovoscope import CaptureSession, get_minicroft
from ovoscope.ocp import assert_ocp_query_response

minicroft = get_minicroft(["my-ocp-skill.openvoiceos"],
                          extra_pipelines=["ovos-ocp-pipeline-plugin-high"])
capture = CaptureSession(minicroft)
capture.capture(Message("recognizer_loop:utterance",
                        {"utterances": ["play lofi hip hop"], "lang": "en-US"}), timeout=20)
messages = capture.finish()
minicroft.stop()

assert_ocp_query_response(messages, min_results=1)
```

The function reads the messages of type `ovos.common_play.query.response`.
It takes the items from `media_list` or `results`.

<!-- check: params ocp:assert_ocp_query_response -->

| Parameter | Default | Requirement |
| :--- | :--- | :--- |
| `messages` | required | The recorded messages |
| `min_results` | `0` | The minimum number of items |
| `media_type` | `None` | Each item has this `media_type`. The check runs only with `min_results` above 0 or with `expected_media` |
| `expected_media` | `None` | For each dictionary, one item has all of its keys and values |
| `stream_url_contains` | `None` | The URI of `ovos.common_play.start` contains this text. `ovos-ocp-pipeline-plugin` does not send this message, so the check fails with it |
| `expected_stream_url` | `None` | The same check under a second name |

## OCPTest

`OCPTest` starts a `MiniCroft` with the lean default pipeline, which has no OCP stage, and it has no argument to add one.
So the OCP query is not sent, and a test with `expected_media` or `expected_stream_url` fails.
Use the form above.

<!-- check: params ocp:OCPTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `skill_ids` | required | Skills to load |
| `utterance` | required | The utterance |
| `mock_responses` | `{}` | URL part to JSON body for HTTP requests |
| `expected_media` | `[]` | Items that the results must contain |
| `expected_stream_url` | `None` | Text in the URI of the start message |
| `lang` | `en-US` | Language |
| `timeout` | `20.0` | Seconds to wait for a result |
| `patch_targets` | `[]` | More functions to replace with the mock |
| `modernize` | `True` | Passed to `MiniCroft` |
| `emit_legacy` | `True` | Passed to `MiniCroft` |

`OCPTest.execute` replaces `requests.get`, `requests.Session.get` and the names in `patch_targets` with the mock.
It does this only when `mock_responses` is not empty.

---

[← Prev](media-fakes.md) · [Home](index.md) · [Next →](phal.md)
