[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/TigreGotico/ovoscope)
[![PyPI](https://img.shields.io/pypi/v/ovoscope)](https://pypi.org/project/ovoscope/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

# OvoScope

<!-- agent-hint
covers: what ovoscope is, how to install it, one test of a real skill
source: pyproject.toml, ovoscope/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/index.md
-->

OvoScope is an end-to-end test framework for [OpenVoiceOS](https://openvoiceos.org) skills and plugins.
It runs OVOS Core in the test process on a `FakeBus`. It needs no message bus server and no audio hardware.
A test sends a message and checks the messages that come back.

![image](https://github.com/user-attachments/assets/10a10ff5-64b7-42fd-86bd-cb6a5db769dd)

## Install

```bash
uv pip install --prerelease=allow ovoscope
```

The pages describe prereleases of ovoscope. The stable release on PyPI is older and does not have all of these features.

## Quickstart

This test loads the hello-world skill and checks what the skill says.

```bash
uv pip install --prerelease=allow ovoscope ovos-skill-hello-world
```

```python
from ovos_bus_client.message import Message
from ovos_bus_client.session import Session
from ovoscope import CaptureSession, get_minicroft

SKILL_ID = "ovos-skill-hello-world.openvoiceos"


def test_hello_world():
    minicroft = get_minicroft([SKILL_ID])
    try:
        session = Session("readme")
        session.pipeline = ["ovos-padacioso-pipeline-plugin-high"]
        utterance = Message("recognizer_loop:utterance",
                            {"utterances": ["hello world"], "lang": "en-US"},
                            {"session": session.serialize()})

        capture = CaptureSession(minicroft)
        assert capture.capture(utterance, timeout=20)

        spoken = [m.data["utterance"] for m in capture.finish()
                  if m.msg_type in ("speak", "ovos.utterance.speak")]
        assert spoken == ["Hello world"]
    finally:
        minicroft.stop()
```

The sentence `Hello world` is the line of the skill's `hello_world.dialog` file for `en-US`.

To compare the full message sequence, use [`End2EndTest`](docs/end2end-test.md).
To test a skill from a table of sentences, use the [`ovoscope golden`](docs/cli.md) command.

## Documentation

| Page | What you get there |
| :--- | :--- |
| [Index](docs/index.md) | All the pages, in reading order |
| [Usage guide](docs/usage-guide.md) | Test patterns for skills |
| [CLI and pytest plugin](docs/cli.md) | The `ovoscope` commands and the pytest options |
| [CI integration](docs/ci-integration.md) | The reusable GitHub Actions workflow |
| [MiniCroft](docs/minicroft.md) | The in-process OVOS Core |
| [End2EndTest](docs/end2end-test.md) | All fields of the declarative test |
| [FAQ](FAQ.md) | Short answers to common problems |
| [OVOS technical manual](https://openvoiceos.github.io/beta-technical-manual/ovoscope-overview/) | OvoScope in the manual of OpenVoiceOS |

## Related projects

- [ovos-core](https://github.com/OpenVoiceOS/ovos-core) is the assistant core that OvoScope runs.
- [ovos-workshop](https://github.com/OpenVoiceOS/ovos-workshop) holds the skill base classes.
- [ovos-bus-client](https://github.com/OpenVoiceOS/ovos-bus-client) holds the `Message` and `Session` classes.

## Credits

[TigreGótico](https://tigregotico.pt) develops OvoScope for [OpenVoiceOS](https://openvoiceos.org).

[![NGI0 Commons Fund](./ngi.png)](https://nlnet.nl/project/OpenVoiceOS)

This project was funded through the [NGI0 Commons Fund](https://nlnet.nl/commonsfund),
a fund established by [NLnet](https://nlnet.nl) with financial support from the
European Commission's [Next Generation Internet](https://ngi.eu) programme, under
the aegis of [DG Communications Networks, Content and Technology](https://commission.europa.eu/about-european-commission/departments-and-executive-agencies/communications-networks-content-and-technology_en)
under grant agreement No [101135429](https://cordis.europa.eu/project/id/101135429).

## License

[Apache 2.0](LICENSE)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
