"""
title: Ming Speech Tags
author: Beau D'Amore
date: 2026-12-28
version: 1.0.0
license: MIT
description: Appends one fixed paragraph to the end of the system prompt that teaches the model the Ming-3.0-TTS inline sound tags ([Sigh], [Laughter], ...), so replies read aloud by the Ming TTS on port 8192 carry those sounds. Idempotent; never adds the paragraph twice. The stream hook and the outlet unwrap bold, italics, code and links the model puts around a tag, so the reply shows and is saved as plain [Tag] text, while it streams and after.
required_open_webui_version: >= 0.11.0
"""

import re
from typing import Any, Dict, Optional, Tuple

from pydantic import BaseModel, Field

# The 14 inline tags of Ming-3.0-TTS, spelled exactly as the model expects them (capitals and hyphens included).
SOUND_TAGS = (
    "Breathing", "Cough", "Sigh", "Laughter", "Surprise-ah", "Surprise-oh", "Dissatisfaction-hnn", "Uhm",
    "Confirmation-en", "Question-ei", "Question-ah", "Question-en", "Question-oh", "Question-huh",
)


def _tag_list(tags) -> str:
    return " ".join(f"[{tag}]" for tag in tags)


DEFAULT_PARAGRAPH = (
    "Your words are spoken aloud by a voice engine that understands sound tags inside the text. "
    "To make a sound where it happens, put one of: "
    f"{_tag_list(SOUND_TAGS)}. "
    "Write each tag exactly as listed, capitals included. "
    "Use a tag only when the sound is real for you in that moment, at most two per reply; most lines need none. "
    "Never invent other tags. "
    "Write the tags as plain text in square brackets, never in bold, italics, code or a link."
)

_TAG = r"\[(?:" + "|".join(re.escape(tag) for tag in SOUND_TAGS) + r")\]"
_MARKER = r"\*{1,3}|_{1,3}|`"
# A marker only opens a wrapped tag when no word character or other marker stands right before it, and only closes one
# when none stands right after it. That keeps the end of one bold span from pairing with the start of the next
# ("**Hello** [Sigh] **World**" stays as written). The marker must touch the tag on both sides: with a space between them
# ("*He pauses.* [Sigh] *"Fine."*") the markers belong to the words around the tag, not to the tag.
_NOT_BEFORE = r"(?<![\w*_`])"
_NOT_AFTER = r"(?![\w*_`])"
# A known tag wrapped in the same markdown marker on both sides: ***[Sigh]***, **[Sigh]**, *[Sigh]*, __[Sigh]__,
# _[Sigh]_, `[Sigh]`. The model is told to write plain tags; this enforces it in code instead of trusting the prompt.
_WRAPPED_TAG = re.compile(_NOT_BEFORE + r"(" + _MARKER + r")(" + _TAG + r")\1" + _NOT_AFTER)
# A known tag turned into an inline markdown link: [Sigh](...). A bracket after a tag is left alone, so a second tag
# ("[Laughter][Sigh]") or a citation ("[Sigh][1]") is never removed.
_LINKED_TAG = re.compile(r"(" + _TAG + r")\([^)\n]*\)")
# Both at once, as the text looks before anything is unwrapped: **[Sigh](...)** is a link inside a wrapper.
_WRAPPED_WHOLE = re.compile(
    _NOT_BEFORE + r"(" + _MARKER + r")" + _TAG + r"(?:\([^)\n]*\))?\1" + _NOT_AFTER
)


def _unwrap(text: str, before: str = "", after: str = "") -> str:
    """Unwrap the tags in `text`. `before` and `after` are the neighbouring characters, looked at but never changed."""
    full = before + text + after
    low = len(before)
    for pattern, group in ((_LINKED_TAG, 1), (_WRAPPED_TAG, 2)):
        high = len(full) - len(after)
        full = pattern.sub(
            lambda m: m.group(group) if m.start() >= low and m.end() <= high else m.group(0), full
        )
    return full[low : len(full) - len(after)]


def unwrap_tags(text: str) -> str:
    return _unwrap(text)


# The end of the streamed text so far that could still turn into a wrapped or linked tag once more text arrives.
# From an opening marker: "**", "**[Si", "**[Sigh]", "**[Sigh]*", "**[Sigh](http", "**[Sigh](x)*", and the finished
# "**[Sigh]**", which still waits for the character after it.
_WRAPPED_TAIL = re.compile(
    _NOT_BEFORE + r"(?P<marker>" + _MARKER + r")"
    r"(?:\[(?P<name>[A-Za-z-]*)"
    r"(?:(?P<closed>\])(?:\([^)\n]*(?:\)(?P<end_link>[*_`]*))?|(?P<end_plain>[*_`]*))?)?"
    r")?\Z"
)
# From a plain tag that may still be followed by a link target: "[", "[Si", "[Sigh]", "[Sigh](http".
_LINK_TAIL = re.compile(r"\[(?P<name>[A-Za-z-]*)(?:(?P<closed>\])(?:\([^)\n]*)?)?\Z")
# Never hold back more than this many characters, so a stray "[" or "*" cannot stall the stream.
_STREAM_HOLD_MAX = 160
# Streams that were cut off never send a finish chunk; cap the number of streams remembered for them.
_STREAM_STATE_MAX = 256


def _known(match) -> bool:
    name = match.group("name")
    if name is None:
        return True
    if match.group("closed"):
        return name in SOUND_TAGS
    return any(tag.startswith(name) for tag in SOUND_TAGS)


def _hold_start(text: str, low: int) -> int:
    """Index of the first character, at or after `low`, from which the rest of `text` must wait for more text."""
    index = low
    while index < len(text):
        char = text[index]
        if char == "[":
            tail, whole = _LINK_TAIL, _LINKED_TAG
        elif char in "*_`":
            tail, whole = _WRAPPED_TAIL, _WRAPPED_WHOLE
        else:
            index += 1
            continue
        match = tail.match(text, index)
        if match and _known(match):
            groups = match.groupdict()
            closing = groups.get("end_link") or groups.get("end_plain") or ""
            if groups.get("marker", "").startswith(closing):
                return index
        # A wrapped or linked tag that is already complete is settled: step over it, so its closing marker is not
        # taken for the opening marker of a new one.
        match = whole.match(text, index)
        index = match.end() if match else index + 1
    return len(text)


def split_stream_text(text: str, before: str = "") -> Tuple[str, str]:
    """Return (ready, held): `ready` is unwrapped and safe to show now, `held` is raw text that waits for the next chunk.
    `before` is the last character already shown."""
    start = _hold_start(before + text, len(before)) - len(before)
    if len(text) - start > _STREAM_HOLD_MAX:
        start = len(text)
    return _unwrap(text[:start], before, text[start : start + 1]), text[start:]


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=0, description="Filter order. Lower runs first.")
        paragraph: str = Field(
            default=DEFAULT_PARAGRAPH,
            description="Text appended to the end of the system prompt. Empty = the filter does nothing.",
        )

    def __init__(self):
        self.name = "Ming Speech Tags"
        self.valves = self.Valves()
        # Per reply that is streaming right now, keyed by (chat id, message id): the raw tail held back, and the last
        # character already shown (a marker right after a word character does not open a wrapped tag).
        self._held: Dict[Any, str] = {}
        self._shown: Dict[Any, str] = {}

    async def inlet(
        self, body: Dict[str, Any], __user__: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        paragraph = self.valves.paragraph
        if not paragraph:
            return body

        messages = body.get("messages")
        if not isinstance(messages, list):
            return body

        # Append, never prepend: the paragraph is static text at the END of the system prompt, so the system prompt
        # before it stays byte-identical from turn to turn and the llama.cpp prompt cache keeps its prefix.
        if (
            messages
            and isinstance(messages[0], dict)
            and messages[0].get("role") == "system"
        ):
            message = messages[0]
            content = message.get("content")
            if isinstance(content, list):
                # Multi-part content (API or pipeline callers; Open WebUI itself sends system prompts as strings).
                # Check the parts as one text and add the paragraph once, to the last text part.
                text_parts = [
                    item
                    for item in content
                    if isinstance(item, dict) and item.get("type") == "text"
                ]
                joined = "\n".join(item.get("text") or "" for item in text_parts)
                if paragraph not in joined:
                    if text_parts:
                        last = text_parts[-1]
                        text = last.get("text") or ""
                        last["text"] = f"{text}\n\n{paragraph}" if text else paragraph
                    else:
                        content.append({"type": "text", "text": paragraph})
            else:
                text = content or ""
                if paragraph not in text:
                    message["content"] = f"{text}\n\n{paragraph}" if text else paragraph
        else:
            messages.insert(0, {"role": "system", "content": paragraph})

        return body

    @staticmethod
    def _remember(state: Dict[Any, str], key: Any, value: str) -> None:
        if not value:
            state.pop(key, None)
            return
        if key not in state and len(state) >= _STREAM_STATE_MAX:
            state.pop(next(iter(state)))
        state[key] = value

    def stream(self, event: Any, __metadata__: Optional[Dict[str, Any]] = None) -> Any:
        # One streamed chunk of the reply. Markers and tags arrive split across chunks ("**", "[", "Sigh", "]", "**"),
        # so the end of the text that could still become a wrapped tag is held back until the next chunk settles it.
        if not isinstance(event, dict):
            return event
        choices = event.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return event
        choice = choices[0]
        delta = choice.get("delta")
        if not isinstance(delta, dict):
            delta = {}
        content = delta.get("content")
        has_text = isinstance(content, str) and content != ""

        metadata = __metadata__ if isinstance(__metadata__, dict) else {}
        message_id = metadata.get("message_id")
        if not message_id:
            # No message to key the held text on: clean what is complete inside this chunk and hold nothing.
            if has_text:
                delta["content"] = unwrap_tags(content)
            return event
        key = (metadata.get("chat_id"), message_id)

        held = self._held.get(key, "")
        shown = self._shown.get(key, "")
        # The text part of this completion is over when it finishes or turns to a tool call: release what is held.
        closing = bool(choice.get("finish_reason")) or bool(delta.get("tool_calls"))
        if has_text or (held and closing):
            text = held + content if has_text else held
            if closing:
                ready, held = _unwrap(text, shown), ""
            else:
                ready, held = split_stream_text(text, shown)
            delta["content"] = ready
            choice["delta"] = delta
            shown = ready[-1:] or shown
        if closing:
            held = shown = ""
        self._remember(self._held, key, held)
        self._remember(self._shown, key, shown)
        return event

    async def outlet(
        self, body: Dict[str, Any], __user__: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        messages = body.get("messages")
        if not isinstance(messages, list) or not messages:
            return body

        # Only the reply just generated; earlier turns were already cleaned when they were saved.
        message = messages[-1]
        if not isinstance(message, dict) or message.get("role") != "assistant":
            return body

        content = message.get("content")
        if isinstance(content, str):
            message["content"] = unwrap_tags(content)
        elif isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                    item["text"] = unwrap_tags(item["text"])

        return body
