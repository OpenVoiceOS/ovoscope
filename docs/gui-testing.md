# GUI messages

<!-- agent-hint
covers: GUICaptureSession
source: ovoscope/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: end2end-test.md, capture-session.md
-->

`GUICaptureSession` records the `gui.*` and `mycroft.gui.*` messages of a bus and checks them.
`End2EndTest` ignores these messages by default, so the two work side by side.
No display runs: the check is on the messages that the skill sends.

## Check a page

Replace `my-skill.author` with the id of a skill that shows a page.

```python
from ovos_bus_client.message import Message

from ovoscope import GUICaptureSession, get_minicroft

minicroft = get_minicroft(["my-skill.author"])

with GUICaptureSession(minicroft.bus) as gui:
    minicroft.bus.emit(Message("recognizer_loop:utterance",
                               {"utterances": ["show my page"], "lang": "en-US"}))
    gui.assert_page_shown("my-skill.author", "main", timeout=5.0)
    gui.assert_namespace_value("my-skill.author", "title", "My page")

minicroft.stop()
```

`assert_page_shown` waits for the message. The namespace assertions do not wait, so put them after it.

## Constructor

<!-- check: params __init__:GUICaptureSession -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `bus` | required | The bus of the test, `minicroft.bus` |
| `prefixes` | `["gui.", "mycroft.gui."]` | Record the types that start with one of these |
| `messages` | `[]` | The recorded messages |

Use it as a context manager, or call `start()` and `stop()`.

## Assertions

<!-- check: members __init__:GUICaptureSession -->

| Method | Requirement |
| :--- | :--- |
| `assert_page_shown(namespace, page, timeout=2.0, exact=True)` | A `page.show` message names this page |
| `assert_template_shown(namespace, template, values=None, timeout=2.0, exact=True)` | The page `SYSTEM_<template>` is shown and has these values |
| `assert_namespace_value(namespace, key, value, exact=True)` | A value message sets the key to this value |
| `assert_namespace_has_key(namespace, key, exact=True)` | A value message sets the key |
| `assert_namespace_cleared(namespace, exact=True)` | The namespace is removed or cleared |

The namespace of a skill is its skill id. With `exact=True`, the namespace and the page name must be equal.
The page name is compared with the last part of the page path.
With `exact=False`, the namespace can be a prefix and the page a part of the name.

## Template pages

A skill that calls `self.gui.show_weather(...)` or a similar method shows a `SYSTEM_*` template and sets its values.
`assert_template_shown` checks the two, and the `SYSTEM_` prefix is optional.

```python
gui.assert_template_shown("my-skill.author", "weather", values={"current_temp": 22})
```

The check does not depend on the display plugin that draws the template.

---

[← Prev](voice-loop.md) · [Home](index.md) · [Next →](bus-coverage.md)
