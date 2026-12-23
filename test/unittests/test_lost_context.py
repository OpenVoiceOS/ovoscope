"""`lost_context` finds a message that lost the session or the address."""
import time

import pytest
from ovos_bus_client.message import Message
from ovos_bus_client.session import Session
from ovos_spec_tools import SpecMessage
from ovos_workshop.decorators import intent_handler
from ovos_workshop.intents import IntentBuilder
from ovos_workshop.skills.fallback import FallbackSkill
from ovos_workshop.skills.ovos import OVOSSkill

from ovoscope import get_minicroft, lost_context, satellite_utterance

SKILL_ID = "ovoscope-unittest-lost-context.test"
FALLBACK_ID = "ovoscope-unittest-lost-context-fallback.test"
OWN_TOPIC = "ovoscope-unittest-lost-context.progress"


class ContextSkill(OVOSSkill):
    """One intent for each way to keep or to lose the context."""

    def initialize(self):
        for word in ("zebra", "walrus", "otter", "badger", "ferret", "weasel", "gecko"):
            self.register_vocabulary(word, word)

    @intent_handler(IntentBuilder("Correct").require("zebra"))
    def handle_correct(self, message: Message):
        self.speak("stripes")

    @intent_handler(IntentBuilder("EmptyContext").require("walrus"))
    def handle_empty_context(self, message: Message):
        self.bus.emit(Message(OWN_TOPIC))
        self.speak("tusks")

    @intent_handler(IntentBuilder("OtherSession").require("otter"))
    def handle_other_session(self, message: Message):
        lost = message.forward(OWN_TOPIC)
        lost.context["session"] = Session("other").serialize()
        self.bus.emit(lost)

    @intent_handler(IntentBuilder("NoAddress").require("badger"))
    def handle_no_address(self, message: Message):
        self.bus.emit(Message(OWN_TOPIC, {}, {"session": message.context["session"]}))

    @intent_handler(IntentBuilder("Raises").require("ferret"))
    def handle_raises(self, message: Message):
        raise RuntimeError("no answer")

    @intent_handler(IntentBuilder("Slow").require("weasel"))
    def handle_slow(self, message: Message):
        time.sleep(1)

    @intent_handler(IntentBuilder("SendsAnotherUtterance").require("gecko"))
    def handle_sends_another_utterance(self, message: Message):
        self.bus.emit(message.forward(SpecMessage.UTTERANCE,
                                      {"utterances": ["zebra"], "lang": "en-US"}))
        self.bus.emit(Message(OWN_TOPIC))


class PolledSkill(FallbackSkill):
    """Answers the fallback poll and does not want the utterance."""

    def can_answer(self, message: Message) -> bool:
        return False

    def initialize(self):
        self.register_fallback(lambda message: False, 50)


@pytest.fixture(scope="module")
def minicroft():
    croft = get_minicroft([SKILL_ID, FALLBACK_ID],
                          extra_skills={SKILL_ID: ContextSkill, FALLBACK_ID: PolledSkill})
    yield croft
    croft.stop()


def test_a_correct_skill_loses_nothing(minicroft):
    assert lost_context(minicroft, SKILL_ID, "zebra") == []


@pytest.mark.parametrize("utterance", ["walrus", "otter", "badger"])
def test_a_lost_message_is_named(minicroft, utterance):
    assert lost_context(minicroft, SKILL_ID, utterance) == [OWN_TOPIC]


def test_the_speech_of_an_earlier_session_is_not_a_lost_message(minicroft):
    earlier = satellite_utterance("zebra")
    earlier.context["session"] = Session("earlier").serialize()
    assert lost_context(minicroft, SKILL_ID, earlier) == []
    # longer than the 0.1 s after which MiniCroft ends the speech of `earlier`
    assert lost_context(minicroft, SKILL_ID, "weasel") == []


def test_session_fields_and_language_reach_the_utterance():
    message = satellite_utterance("zebra", lang="pt-PT", pipeline=["a-pipeline"])
    assert message.data == {"utterances": ["zebra"], "lang": "pt-PT"}
    assert message.context["session"]["lang"] == "pt-PT"
    assert message.context["session"]["pipeline"] == ["a-pipeline"]


@pytest.mark.parametrize("skill_id, utterance", [
    (SKILL_ID, "zorbax flibnork"),      # nothing matches
    (FALLBACK_ID, "zorbax flibnork"),   # the skill only answers the poll
    (FALLBACK_ID, "zebra"),             # another skill handles it
    (SKILL_ID, "ferret"),               # the handler raises
])
def test_an_utterance_that_the_skill_did_not_handle_fails(minicroft, skill_id, utterance):
    with pytest.raises(AssertionError, match=f"{skill_id} did not handle"):
        lost_context(minicroft, skill_id, utterance)


def test_the_end_of_another_utterance_does_not_count(minicroft):
    # the capture ends before the message that `gecko` loses
    with pytest.raises(AssertionError, match="another one ended first"):
        lost_context(minicroft, SKILL_ID, "gecko")


def test_an_utterance_that_does_not_end_fails(minicroft):
    message = satellite_utterance("zebra")
    message.msg_type = OWN_TOPIC
    with pytest.raises(AssertionError, match="did not end within 0.2 s"):
        lost_context(minicroft, SKILL_ID, message, timeout=0.2)


@pytest.mark.parametrize("context", [
    {"source": "sat-7"},
    {"source": "sat-7", "session": Session("default").serialize()},
    {"session": Session("abc").serialize()},
])
def test_an_utterance_with_no_context_to_lose_is_refused(minicroft, context):
    message = Message(SpecMessage.UTTERANCE, {"utterances": ["zebra"]}, context)
    with pytest.raises(ValueError):
        lost_context(minicroft, SKILL_ID, message)
