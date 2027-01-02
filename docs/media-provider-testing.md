# Media providers

<!-- agent-hint
covers: ovoscope.media_provider, the harness for opm.media.provider plugins
source: ovoscope/media_provider.py
generated: no
verify: python3 docs/check_examples.py
see: media-testing.md
-->

A media provider is an `opm.media.provider` plugin that searches a media catalog. Providers replace OCP search skills.
`MediaProviderHarness` calls the methods of a provider and checks its results.
The harness imports no provider class and no `mediavocab` type. The test gives these objects.

## Search test

```python
from mediavocab import Signals

from ovoscope import MediaProviderHarness

harness = MediaProviderHarness.from_entrypoint(
    "my-provider",
    config={"url": "http://media.local"},
    mock_api=mock_client,
)
harness.assert_entrypoint_registered()
releases = harness.search(Signals(title="worms"))
assert releases
```

`mock_api` replaces the client of the provider, in the attribute `_api` by default.

## What a provider needs

The `MediaProvider` class of `ovos-plugin-manager` has the methods `search` and `shutdown`.
The harness also has drivers for `is_available`, `serves`, `search_safe` and `featured_media`.
These drivers, `assert_routes`, `assert_not_routes` and `assert_returns_playables` work only
when your provider defines the method that they call.

## Constructors

| Constructor | Use |
| :--- | :--- |
| `from_entrypoint(name, config=None, group="opm.media.provider", mock_api=None, api_attr="_api", call_timeout=30.0)` | Load the plugin by its entry point |
| `from_class(provider_cls, config=None, mock_api=None, api_attr="_api", call_timeout=30.0)` | Wrap a class that the test has |

`from_entrypoint` raises `AssertionError` when the entry point is absent or occurs two times.

## Drivers

<!-- check: members media_provider:MediaProviderHarness -->

| Method | Calls on the provider |
| :--- | :--- |
| `is_available()` | `is_available()` |
| `serves(signals, context=None)` | `serves(signals, context)` |
| `search(signals, lang="en-us")` | `search(signals, lang=lang)` |
| `search_safe(signals, context=None, lang="en-us")` | `search_safe(signals, context=context, lang=lang)` |
| `featured_media(lang="en-us")` | `featured_media(lang=lang)` |

A call that takes more than `call_timeout` seconds raises `TimeoutError`.

## Assertions

<!-- check: members media_provider:MediaProviderHarness -->

| Method | Requirement |
| :--- | :--- |
| `assert_entrypoint_registered(name=None, group=None)` | The entry point exists |
| `assert_routes(signals, context=None)` | `serves` returns true |
| `assert_not_routes(signals, context=None)` | `serves` returns false |
| `assert_returns_playables(signals, context=None, lang="en-us")` | `search_safe` returns results, each with a `uri`, a `work` and a `match_confidence` from 0 to 1 |

## Attributes

<!-- check: members media_provider:MediaProviderHarness -->

| Attribute | Value |
| :--- | :--- |
| `provider` | The provider instance |
| `api` | The `mock_api` object |
| `entrypoint_name` | Set by `from_entrypoint` |
| `entrypoint_group` | The entry point group |

---

[← Prev](media-testing.md) · [Home](index.md) · [Next →](media-backend-conformance.md)
