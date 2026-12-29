"""Shared pieces of the offline filter tests: loading a filter file as a module and driving its stream hook."""
import asyncio
import importlib.util
from pathlib import Path

FILTER_DIR = Path(__file__).resolve().parent.parent / "filter"
META = {"chat_id": "chat-1", "message_id": "msg-1"}


def load(stem):
    spec = importlib.util.spec_from_file_location(stem, FILTER_DIR / f"{stem}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


chatterbox = load("chatterbox_speech_tags_filter")
ming = load("ming_speech_tags_filter")


def run(coro):
    return asyncio.run(coro)


def chunk(text=None, finish=None, tool_calls=None):
    delta = {}
    if text is not None:
        delta["content"] = text
    if tool_calls is not None:
        delta["tool_calls"] = tool_calls
    return {"choices": [{"delta": delta, "finish_reason": finish}]}


def stream_all(flt, pieces, metadata=META):
    """Feed the pieces as chunks, the last one carrying finish_reason, and return the text that came out."""
    out = []
    for i, piece in enumerate(pieces):
        event = flt.stream(chunk(piece, finish="stop" if i == len(pieces) - 1 else None), __metadata__=metadata)
        out.append(event["choices"][0]["delta"].get("content") or "")
    return "".join(out)
