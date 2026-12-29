"""
title: Speech Delivery Tags
author: Beau D'Amore
date: 2026-11-10
version: 1.2.0
license: MIT
description: Appends one fixed paragraph to the end of the system prompt that teaches the model the Chatterbox-Turbo delivery tags ([happy], [sigh], ...), so replies read aloud by the TTS on port 8187 carry tone and sounds. Idempotent; never adds the paragraph twice. The stream hook and the outlet unwrap bold, italics, code and links the model puts around a tag, so the reply shows and is saved as plain [tag] text, while it streams and after.
required_open_webui_version: >= 0.11.0
"""

import re
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

TONE_TAGS = ("angry", "fear", "surprised", "happy", "sarcastic", "crying", "dramatic", "whispering")
SOUND_TAGS = ("chuckle", "laugh", "sigh", "gasp", "groan", "cough", "sniff", "shush", "clear throat")


def _tag_list(tags) -> str:
    return " ".join(f"[{tag}]" for tag in tags)


DEFAULT_PARAGRAPH = (
    "Your words are spoken aloud by a voice engine that understands delivery tags inside the text. "
    "To set the tone of a sentence, start it with exactly one of: "
    f"{_tag_list(TONE_TAGS)}. "
    "To make a sound where it happens, put one of: "
    f"{_tag_list(SOUND_TAGS)}. "
    "Use a tag only when the feeling is real for you in that moment, at most two per reply; most lines need none. "
    "Never invent other tags. "
    "Write the tags as plain text in square brackets, never in bold, italics, code or a link."
)

ALL_TAGS = TONE_TAGS + SOUND_TAGS
_TAG = r"\[(?:" + "|".join(re.escape(tag) for tag in ALL_TAGS) + r")\]"
# A known tag wrapped in the same markdown marker on both sides: ***[sigh]***, **[sigh]**, *[sigh]*, __[sigh]__,
# _[sigh]_, `[sigh]`. The model is told to write plain tags; this enforces it in code instead of trusting the prompt.
_WRAPPED_TAG = re.compile(r"(\*{1,3}|_{1,3}|`)\s*(" + _TAG + r")\s*\1")
# A known tag turned into a markdown link: [sigh](...) or [sigh][ref].
_LINKED_TAG = re.compile(r"(" + _TAG + r")(?:\([^)\n]*\)|\[[^\]\n]*\])")


def unwrap_tags(text: str) -> str:
    text = _WRAPPED_TAG.sub(r"\2", text)
    return _LINKED_TAG.sub(r"\1", text)


# The end of the streamed text so far that could still turn into a wrapped or linked tag once more text arrives:
# an opening marker ("**"), a marker plus the start of a tag ("**[si"), a tag waiting for its closing marker
# ("**[sigh]*"), or a plain tag that may still be followed by a link target ("[sigh](").
_OPEN_TAG = re.compile(
    r"(?:(?:\*{1,3}|_{1,3}|`)\s*)?"
    r"(?:\[(?P<name>[a-z ]*)(?P<closed>\](?:\s*(?:\*{0,3}|_{0,3})|\([^)\n]*|\[[^\]\n]*)?)?)?\Z"
)
# Never hold back more than this many characters, so a stray "[" or "*" cannot stall the stream.
_STREAM_HOLD_MAX = 160
# Streams that were cut off never send a finish chunk; cap the number of held tails kept for them.
_STREAM_STATE_MAX = 256


def split_stream_text(text: str):
    """Return (ready, held): `ready` is safe to show now, `held` waits for the next chunk."""
    text = unwrap_tags(text)
    match = _OPEN_TAG.search(text)
    start = match.start() if match else len(text)
    if start < len(text):
        name = match.group("name")
        if name is not None:
            if match.group("closed"):
                known = name in ALL_TAGS
            else:
                known = any(tag.startswith(name) for tag in ALL_TAGS)
            if not known:
                start = len(text)
        if len(text) - start > _STREAM_HOLD_MAX:
            start = len(text)
    return text[:start], text[start:]


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=0, description="Filter order. Lower runs first.")
        paragraph: str = Field(
            default=DEFAULT_PARAGRAPH,
            description="Text appended to the end of the system prompt. Empty = the filter does nothing.",
        )

    def __init__(self):
        self.name = "Speech Delivery Tags"
        self.valves = self.Valves()
        # Held tail of each reply that is streaming right now, keyed by (chat id, message id).
        self._held: Dict[Any, str] = {}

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

    def _set_held(self, key: Any, held: str) -> None:
        if not held:
            self._held.pop(key, None)
            return
        if key not in self._held and len(self._held) >= _STREAM_STATE_MAX:
            self._held.pop(next(iter(self._held)))
        self._held[key] = held

    def stream(self, event: Any, __metadata__: Optional[Dict[str, Any]] = None) -> Any:
        # One streamed chunk of the reply. Markers and tags arrive split across chunks ("**", "[", "sigh", "]", "**"),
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
        # The text part of this completion is over when it finishes or turns to a tool call: release what is held.
        closing = bool(choice.get("finish_reason")) or bool(delta.get("tool_calls"))
        if has_text:
            ready, held = split_stream_text(held + content)
            if closing:
                ready, held = ready + held, ""
            delta["content"] = ready
            self._set_held(key, held)
        elif held and closing:
            delta["content"] = held
            choice["delta"] = delta
            self._set_held(key, "")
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
