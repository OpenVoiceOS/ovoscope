# FAQ

Common questions and gotchas when using OvoScope.

## Does OvoScope need a real OVOS install running?
No. `MiniCroft` runs the skill manager and intent pipeline in-process on a
`FakeBus` — there is no WebSocket server, no PulseAudio/audio stack, and no
network access required for `record`/`run`/`diff`/`validate`. Only
`record --live` connects to a running OVOS. See
[docs/index.md](docs/index.md) for what the in-process harness does and does
not cover, and [docs/phal.md](docs/phal.md) / [docs/audio-testing.md](docs/audio-testing.md)
for the separate PHAL and audio harnesses.

## Why did my test fail with extra/missing messages I didn't expect?
Only the keys you specify in `expected.data` and `expected.context` are
checked — extra keys in the received message are ignored. If a message you
didn't list is showing up as unexpected, check `ignore_messages` (see
[docs/end2end-test.md](docs/end2end-test.md)) — some message types (e.g.
`recognizer_loop:audio_output_end`, `ovos.skills.settings_changed`) come from
a timer or another thread and are commonly filtered out.

## My fixture recording is flaky / times out.
Increase `--timeout` on `ovoscope record`, or the `timeout` kwarg on
`End2EndTest.from_message`. If the skill under test depends on plugins that
take time to warm up (e.g. `ovos-m2v-pipeline` syncing its label index),
see `m2v_warmup` in [docs/intent-cases.md](docs/intent-cases.md) for how
`ovoscope.intent_cases` handles that deterministically.

## Why does my recording fail when I run it?
A recording of an utterance holds values of its own run, for example the
`utterance_id`, and the test compares them
([issue 279](https://github.com/OpenVoiceOS/ovoscope/issues/279)). Read the
sequence from the recording and write the expected messages by hand, with only
the keys that matter.

## How do I test a skill that isn't installed as a plugin yet?
Pass the class with `extra_skills`:
`get_minicroft(["my-skill.test"], extra_skills={"my-skill.test": MySkillClass})`. See
[docs/minicroft.md](docs/minicroft.md).

## How do I check that the answer reaches the device that asked?
Call `lost_context(minicroft, skill_id, "<utterance>")`. It returns the types
of the messages that lost the session or the address of the utterance, and the
list must be empty. See [docs/lost-context.md](docs/lost-context.md).

## How do I test multiple languages?
Pass `secondary_langs=[...]` to `get_minicroft()` so Adapt/Padatious
register vocab for each locale. See "Multilingual Testing" in
[docs/minicroft.md](docs/minicroft.md).

## Where do I report a bug or ask something not covered here?
Open an issue on [GitHub](https://github.com/OpenVoiceOS/ovoscope/issues).
