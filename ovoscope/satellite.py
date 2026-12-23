"""Find the messages that lose the session or the address of an utterance.

A component that handles an utterance answers with ``message.forward`` or
``message.reply``. Both keep the session of the utterance and the name of the
device that sent it (OVOS-MSG-1 §3.1, §4.1). A message that is made with a new
context loses both, and the answer does not reach that device.

A test in the default session and without a ``source`` cannot see this fault,
because it has nothing to lose. The functions here send the utterance as a
satellite does: with a named session and with a device name in ``source``.
"""
from uuid import uuid4

from ovos_bus_client.message import Message
from ovos_bus_client.session import Session
from ovos_spec_tools import SpecMessage

from ovoscope import (
    DEFAULT_IGNORED,
    CaptureSession,
    MiniCroft,
    _describe_messages,
    both_spellings,
)

SATELLITE_DEVICE = "sat-7"


def satellite_utterance(utterance: str, lang: str = "en-US", **session_fields) -> Message:
    """Build an utterance as a satellite sends it, in a session of its own.

    Args:
        utterance: The text of the utterance.
        lang: The language of the utterance and of its session.
        session_fields: Other arguments of ``Session``, for example ``pipeline``.
    """
    session = Session(f"satellite-{uuid4()}", lang=lang, **session_fields)
    return Message(SpecMessage.UTTERANCE,
                   {"utterances": [utterance], "lang": lang},
                   {"source": SATELLITE_DEVICE, "destination": "skills",
                    "session": session.serialize()})


def _session_id(message: Message) -> str:
    return (message.context.get("session") or {}).get("session_id") or "default"


def lost_context(minicroft: MiniCroft, skill_id: str, utterance: str | Message,
                 lang: str = "en-US", timeout: float = 20) -> list[str]:
    """Send one utterance and return the types of the messages that lost its context.

    A message is in the list when its session is not the session of the
    utterance (the ``session_id`` is compared), or when the device that sent
    the utterance is neither its ``source`` nor its ``destination``. The list is empty for a correct skill.

    Args:
        minicroft: A running MiniCroft that has the skill loaded.
        skill_id: The skill or pipeline plugin that must handle the utterance.
        utterance: The text, or a ``Message`` with a named session and a
            ``source`` (see :func:`satellite_utterance`).
        lang: The language of the text. Not used when *utterance* is a ``Message``.
        timeout: Seconds to wait for the end of the utterance.

    Raises:
        ValueError: *utterance* is a ``Message`` that has no context to lose.
        AssertionError: *skill_id* did not handle the utterance, its intent
            handler raised, or the utterance did not end within *timeout*. The list
            then proves nothing.
    """
    if isinstance(utterance, str):
        utterance = satellite_utterance(utterance, lang)
    device, session_id = utterance.context.get("source"), _session_id(utterance)
    if not device or session_id == "default":
        raise ValueError("the utterance needs a source and a session that is not 'default'")

    # MiniCroft sends the end of the speech from a timer, so the one of an
    # earlier utterance can arrive in this capture.
    capture = CaptureSession(minicroft, ignore_messages=DEFAULT_IGNORED + both_spellings(
        [SpecMessage.AUDIO_OUTPUT_ENDED.value]))
    capture.capture(utterance, timeout=timeout)
    messages = capture.finish()

    # ovos-core stamps each utterance with an id. A handler can send another
    # utterance, and a slow one of an earlier test can end in this capture:
    # neither shows that this utterance ended or was handled.
    utterance_id = next((m.context["utterance_id"] for m in messages
                         if _session_id(m) == session_id and "utterance_id" in m.context), None)
    own = [m for m in messages if m.context.get("utterance_id") == utterance_id]
    if not any(m.msg_type == SpecMessage.UTTERANCE_HANDLED for m in own):
        raise AssertionError(f"the utterance did not end within {timeout} s, or another "
                             "one ended first\n" + _describe_messages(messages))
    # An answer to a poll (fallback, stop) also carries a skill_id, so only the
    # end of the handler shows that this skill handled the utterance.
    if not any(m.msg_type == SpecMessage.INTENT_HANDLER_COMPLETE
               and m.data.get("skill_id") == skill_id for m in own):
        raise AssertionError(f"{skill_id} did not handle the utterance\n"
                             + _describe_messages(messages))
    return [m.msg_type for m in messages
            if _session_id(m) != session_id
            or device not in (m.context.get("source"), m.context.get("destination"))]
