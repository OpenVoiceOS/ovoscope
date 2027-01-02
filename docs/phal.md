# PHAL

<!-- agent-hint
covers: ovoscope.phal, MiniPHAL and PHALTest for PHAL plugins
source: ovoscope/phal.py
generated: no
verify: python3 docs/check_examples.py
see: usage-guide.md
-->

A PHAL plugin connects OpenVoiceOS with the hardware or the operating system.
`ovoscope.phal` loads such a plugin on a `FakeBus`, so a test needs no `MiniCroft` and no skill.

## Test a plugin

Give a factory for each plugin, and put its id in `plugin_ids`.

```python
from ovos_bus_client.message import Message
from ovos_plugin_manager.templates.phal import PHALPlugin

from ovoscope.phal import MiniPHAL


class EchoPlugin(PHALPlugin):
    def __init__(self, bus=None, config=None):
        super().__init__(bus=bus, name="echo", config=config)
        self.bus.on("test.ping", lambda m: self.bus.emit(m.response({"ok": True})))


with MiniPHAL(plugin_ids=["echo"],
              plugin_factories={"echo": lambda bus: EchoPlugin(bus=bus)}) as phal:
    phal.emit(Message("test.ping"))
    phal.assert_emitted("test.ping.response")
```

The factory receives the `FakeBus` of the harness. The harness calls `shutdown()` of the plugin at the end.

A plugin that only `plugin_ids` names, with no factory and no instance, does not load.
The harness passes a `plugin_id` argument that `PHALPlugin` does not accept, so it raises `RuntimeError`.

## MiniPHAL

<!-- check: params phal:MiniPHAL -->

| Parameter | Default | Effect |
| :--- | :--- | :--- |
| `plugin_ids` | `None` | The plugins to load |
| `plugin_instances` | `None` | `{id: object}` for plugins that the test made |
| `plugin_factories` | `None` | `{id: function(bus)}`. It has priority over an instance |
| `config` | `None` | `{id: configuration}` for a plugin that the harness loads by id |
| `modernize` | `True` | A legacy topic also reaches `ovos.*` listeners |
| `emit_legacy` | `True` | An `ovos.*` topic also reaches legacy listeners |
| `tolerate_load_errors` | `False` | Record a load error in `load_errors` and continue |

An instance or a factory for an id that is not in `plugin_ids` is not used.

<!-- check: members phal:MiniPHAL -->

| Member | Effect |
| :--- | :--- |
| `emit(msg, wait=0.05)` | Send a message and wait |
| `assert_emitted(msg_type, timeout=2.0)` | Require a message of this type, and return it |
| `assert_not_emitted(msg_type, wait=0.2)` | Require that no message of this type arrives |
| `clear_captured()` | Remove the recorded messages |
| `load_errors` | The plugins that did not load |

## PHALTest

`PHALTest` holds one test as data.

```python
from ovoscope.phal import PHALTest

PHALTest(
    plugin_ids=["echo"],
    plugin_factories={"echo": lambda bus: EchoPlugin(bus=bus)},
    trigger_message=Message("test.ping"),
    expected_types=["test.ping.response"],
).execute()
```

<!-- check: params phal:PHALTest -->

| Field | Default | Effect |
| :--- | :--- | :--- |
| `plugin_ids` | required | The plugins to load |
| `trigger_message` | required | The message to send |
| `expected_types` | `[]` | Types that must arrive |
| `forbidden_types` | `[]` | Types that must not arrive |
| `plugin_instances` | `{}` | As for `MiniPHAL` |
| `plugin_factories` | `{}` | As for `MiniPHAL` |
| `config` | `{}` | As for `MiniPHAL` |
| `timeout` | `5.0` | Seconds to wait for each expected type |
| `modernize` | `True` | As for `MiniPHAL` |
| `emit_legacy` | `True` | As for `MiniPHAL` |
| `tolerate_load_errors` | `False` | As for `MiniPHAL` |

`execute()` returns the recorded messages.

---

[← Prev](ocp.md) · [Home](index.md) · [Next →](listener.md)
