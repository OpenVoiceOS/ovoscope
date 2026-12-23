"""The routing check accepts an utterance under either name of the entry topic.

`ovos.utterance.handle` is the entry topic of OVOS-PIPELINE-1 §9.1, and
`recognizer_loop:utterance` is its legacy name. The assistant core answers with
a `reply`, which swaps `source` and `destination`, so the check must expect the
swapped pair after the entry message, whichever name the test sends.
"""
import pytest
from ovos_bus_client.message import Message
from ovos_bus_client.session import Session
from ovos_spec_tools import SpecMessage, migration_counterpart
from ovos_workshop.decorators import intent_handler
from ovos_workshop.intents import IntentBuilder
from ovos_workshop.skills.ovos import OVOSSkill

from ovoscope import (ADAPT_PIPELINE, DEFAULT_IGNORED, End2EndTest,
                      get_minicroft)

SKILL_ID = "ovoscope-unittest-entry-point.test"
DEVICE = "sat-7"
ENTRY_TOPICS = [
    pytest.param(SpecMessage.UTTERANCE.value, marks=pytest.mark.xfail(
        strict=True, raises=AssertionError, reason="ovoscope#276")),
    migration_counterpart(SpecMessage.UTTERANCE),
]


class RoutedSkill(OVOSSkill):
    """Answers one utterance correctly, and another with an empty context."""

    def initialize(self):
        self.register_vocabulary("zebra", "Zebra")
        self.register_vocabulary("walrus", "Walrus")

    @intent_handler(IntentBuilder("Correct").require("Zebra"))
    def handle_correct(self, message: Message):
        self.speak("stripes")

    @intent_handler(IntentBuilder("Lost").require("Walrus"))
    def handle_lost(self, message: Message):
        self.bus.emit(Message(SpecMessage.SPEAK, {"utterance": "tusks"}))


@pytest.fixture(scope="module")
def minicroft():
    croft = get_minicroft([SKILL_ID], extra_skills={SKILL_ID: RoutedSkill},
                          default_pipeline=ADAPT_PIPELINE)
    yield croft
    croft.stop()


def run(minicroft, topic, utterance, intent, answer):
    """Send `utterance` as a satellite, with the default `entry_points`."""
    message = Message(topic, {"utterances": [utterance], "lang": "en-US"},
                      {"session": Session("abc").serialize(),
                       "source": DEVICE, "destination": "skills"})
    return End2EndTest(
        minicroft=minicroft,
        skill_ids=[SKILL_ID],
        source_message=message,
        expected_messages=[
            message,
            Message(f"{SKILL_ID}.activate"),
            Message(SpecMessage.INTENT_MATCHED),
            Message(SpecMessage.INTENT_HANDLER_START),
            Message(f"{SKILL_ID}:{intent}"),
            Message("mycroft.skill.handler.start"),
            Message(SpecMessage.SPEAK, {"utterance": answer}),
            Message("recognizer_loop:audio_output_start"),
            Message("mycroft.skill.handler.complete"),
            Message(SpecMessage.INTENT_HANDLER_COMPLETE),
            Message(SpecMessage.UTTERANCE_HANDLED),
        ],
        # the mock audio service sends this from a timer
        ignore_messages=DEFAULT_IGNORED + ["recognizer_loop:audio_output_end"],
    ).execute(timeout=20)


@pytest.mark.parametrize("topic", ENTRY_TOPICS)
def test_a_correct_skill_passes(minicroft, topic):
    messages = run(minicroft, topic, "zebra", "Correct", "stripes")
    assert messages[0].msg_type == topic


@pytest.mark.parametrize("topic", ENTRY_TOPICS)
def test_a_lost_context_fails(minicroft, topic):
    with pytest.raises(AssertionError,
                       match="source doesnt match! expected 'skills' got 'None'"):
        run(minicroft, topic, "walrus", "Lost", "tusks")
