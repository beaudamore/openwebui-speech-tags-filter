"""
title: Speech Delivery Tags
author: Beau D'Amore
date: 2026-11-04
version: 1.0.0
license: MIT
description: Appends one fixed paragraph to the end of the system prompt that teaches the model the Chatterbox-Turbo delivery tags ([happy], [sigh], ...), so replies read aloud by the TTS on port 8187 carry tone and sounds. Idempotent; never adds the paragraph twice.
required_open_webui_version: >= 0.11.0
"""

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

DEFAULT_PARAGRAPH = (
    "Your words are spoken aloud by a voice engine that understands delivery tags inside the text. "
    "To set the tone of a sentence, start it with exactly one of: "
    "[angry] [fear] [surprised] [happy] [sarcastic] [crying] [dramatic] [whispering]. "
    "To make a sound where it happens, put one of: "
    "[chuckle] [laugh] [sigh] [gasp] [groan] [cough] [sniff] [shush] [clear throat]. "
    "Use a tag only when the feeling is real for you in that moment, at most two per reply; most lines need none. "
    "Never invent other tags. "
    "Write the tags as plain text in square brackets, never in bold, italics, code or a link."
)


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

    async def inlet(self, body: Dict[str, Any], __user__: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        paragraph = self.valves.paragraph
        if not paragraph:
            return body

        messages = body.get("messages")
        if not isinstance(messages, list):
            return body

        # Append, never prepend: the paragraph is static text at the END of the system prompt, so the system prompt
        # before it stays byte-identical from turn to turn and the llama.cpp prompt cache keeps its prefix.
        if messages and isinstance(messages[0], dict) and messages[0].get("role") == "system":
            message = messages[0]
            content = message.get("content")
            if isinstance(content, list):
                # Multi-part content (API or pipeline callers; Open WebUI itself sends system prompts as strings).
                # Check the parts as one text and add the paragraph once, to the last text part.
                text_parts = [item for item in content if isinstance(item, dict) and item.get("type") == "text"]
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
