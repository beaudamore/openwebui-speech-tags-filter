"""Offline tests of what both filter files do the same way: the inlet's paragraph append, the tag unwrapping, the
stream hold-back and the outlet. Each test runs once per filter, with that filter's own tags.
No server, no model, no database; needs only pydantic and pytest.

Run from the repo root:
  python3 -m pytest tests -q
"""
from types import SimpleNamespace

import pytest

from helpers import META, chatterbox, chunk, ming, run, stream_all

CASES = [
    # mod: the filter module; tags: its full tag list; a, b: two of its tags; left, right: the two halves of `a`
    SimpleNamespace(mod=chatterbox, tags=chatterbox.ALL_TAGS, a="sigh", b="gasp", left="si", right="gh"),
    SimpleNamespace(mod=ming, tags=ming.SOUND_TAGS, a="Sigh", b="Cough", left="Si", right="gh"),
]


@pytest.fixture(params=CASES, ids=["chatterbox", "ming"])
def case(request):
    return request.param


# --- the tag list and the paragraph ----------------------------------------------------------------------------------

def test_paragraph_lists_every_tag_once(case):
    assert len(case.tags) == len(set(case.tags))
    for tag in case.tags:
        assert case.mod.DEFAULT_PARAGRAPH.count(f"[{tag}]") == 1


# --- inlet -----------------------------------------------------------------------------------------------------------

def test_inlet_appends_to_string_system_prompt_once(case):
    flt = case.mod.Filter()
    body = {"messages": [{"role": "system", "content": "You are Jake."}, {"role": "user", "content": "hi"}]}
    run(flt.inlet(body))
    assert body["messages"][0]["content"] == "You are Jake.\n\n" + case.mod.DEFAULT_PARAGRAPH
    run(flt.inlet(body))
    assert body["messages"][0]["content"].count(case.mod.DEFAULT_PARAGRAPH) == 1


def test_inlet_inserts_system_message_when_none(case):
    flt = case.mod.Filter()
    body = {"messages": [{"role": "user", "content": "hi"}]}
    run(flt.inlet(body))
    assert body["messages"][0] == {"role": "system", "content": case.mod.DEFAULT_PARAGRAPH}
    assert len(body["messages"]) == 2


def test_inlet_list_content_appends_to_last_text_part_once(case):
    flt = case.mod.Filter()
    parts = [{"type": "text", "text": "A"}, {"type": "image_url", "image_url": {}}, {"type": "text", "text": "B"}]
    body = {"messages": [{"role": "system", "content": parts}]}
    run(flt.inlet(body))
    run(flt.inlet(body))
    assert parts[0]["text"] == "A"
    assert parts[2]["text"] == "B\n\n" + case.mod.DEFAULT_PARAGRAPH


def test_inlet_list_content_without_text_part_gets_one(case):
    flt = case.mod.Filter()
    parts = [{"type": "image_url", "image_url": {}}]
    run(flt.inlet({"messages": [{"role": "system", "content": parts}]}))
    assert parts[1] == {"type": "text", "text": case.mod.DEFAULT_PARAGRAPH}


def test_inlet_empty_paragraph_does_nothing(case):
    flt = case.mod.Filter()
    flt.valves.paragraph = ""
    body = {"messages": [{"role": "user", "content": "hi"}]}
    run(flt.inlet(body))
    assert body == {"messages": [{"role": "user", "content": "hi"}]}


# --- unwrap_tags -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("wrapped", [
    "**[{}]**", "*[{}]*", "***[{}]***", "__[{}]__", "_[{}]_", "`[{}]`", "[{}](http://x)",
])
def test_unwrap_known_tag(case, wrapped):
    assert case.mod.unwrap_tags(wrapped.format(case.a) + " Come closer.") == f"[{case.a}] Come closer."


@pytest.mark.parametrize("text", [
    "**[bold]** stays", "**important** stays", "[a link](http://x) stays", "`[code]` stays", "plain [{}] stays",
])
def test_unwrap_leaves_everything_else(case, text):
    text = text.format(case.a)
    assert case.mod.unwrap_tags(text) == text


# --- stream ----------------------------------------------------------------------------------------------------------

def test_stream_unwraps_tag_split_across_chunks(case):
    flt = case.mod.Filter()
    pieces = ["Hello ", "**", "[", case.left, case.right, "]", "**", " there."]
    assert stream_all(flt, pieces) == f"Hello [{case.a}] there."
    assert flt._held == {}


def test_stream_unwraps_link_split_across_chunks(case):
    flt = case.mod.Filter()
    assert stream_all(flt, [f"[{case.a}]", "(http://", "x)", " ha."]) == f"[{case.a}] ha."


def test_stream_passes_ordinary_markdown_unchanged(case):
    flt = case.mod.Filter()
    pieces = ["This is ", "**", "bold", "**", " and a ", "[link]", "(http://x)", " and [1] ", "done."]
    assert stream_all(flt, pieces) == "".join(pieces)
    assert flt._held == {}


def test_stream_releases_held_text_on_finish_without_text(case):
    flt = case.mod.Filter()
    first = flt.stream(chunk("ok **"), __metadata__=META)
    assert first["choices"][0]["delta"]["content"] == "ok "
    last = flt.stream(chunk(finish="stop"), __metadata__=META)
    assert last["choices"][0]["delta"]["content"] == "**"
    assert flt._held == {}


def test_stream_releases_held_text_on_tool_call(case):
    flt = case.mod.Filter()
    flt.stream(chunk("wait ["), __metadata__=META)
    event = flt.stream(chunk(tool_calls=[{"index": 0}]), __metadata__=META)
    assert event["choices"][0]["delta"]["content"] == "["
    assert flt._held == {}


def test_stream_without_message_id_holds_nothing(case):
    flt = case.mod.Filter()
    event = flt.stream(chunk(f"**[{case.a}]** and **"), __metadata__={})
    assert event["choices"][0]["delta"]["content"] == f"[{case.a}] and **"
    assert flt._held == {}


def test_stream_keeps_chats_apart(case):
    flt = case.mod.Filter()
    other = {"chat_id": "chat-2", "message_id": "msg-9"}
    flt.stream(chunk("a **"), __metadata__=META)
    flt.stream(chunk("b `"), __metadata__=other)
    one = flt.stream(chunk(f"[{case.a}]** x", finish="stop"), __metadata__=META)
    two = flt.stream(chunk(f"[{case.b}]` y", finish="stop"), __metadata__=other)
    assert one["choices"][0]["delta"]["content"] == f"[{case.a}] x"
    assert two["choices"][0]["delta"]["content"] == f"[{case.b}] y"


def test_stream_hold_is_capped_in_one_chunk(case):
    flt = case.mod.Filter()
    long_link = f"[{case.a}](" + "x" * (case.mod._STREAM_HOLD_MAX + 10)
    event = flt.stream(chunk(long_link), __metadata__=META)
    assert event["choices"][0]["delta"]["content"] == long_link
    assert flt._held == {}


def test_stream_hold_is_capped_across_chunks(case):
    flt = case.mod.Filter()
    first = flt.stream(chunk(f"[{case.a}]("), __metadata__=META)
    assert first["choices"][0]["delta"]["content"] == ""
    rest = "x" * (case.mod._STREAM_HOLD_MAX + 10)
    second = flt.stream(chunk(rest), __metadata__=META)
    assert second["choices"][0]["delta"]["content"] == f"[{case.a}](" + rest
    assert flt._held == {}


def test_stream_state_is_capped_and_drops_the_oldest(case):
    flt = case.mod.Filter()
    for i in range(case.mod._STREAM_STATE_MAX + 5):
        flt.stream(chunk("x **"), __metadata__={"chat_id": "c", "message_id": f"m{i}"})
    assert len(flt._held) == case.mod._STREAM_STATE_MAX
    assert ("c", "m0") not in flt._held and ("c", f"m{case.mod._STREAM_STATE_MAX + 4}") in flt._held


def test_stream_ignores_events_without_choices(case):
    flt = case.mod.Filter()
    for event in ("text", {}, {"choices": []}, {"choices": ["x"]}):
        assert flt.stream(event, __metadata__=META) == event


# --- outlet ----------------------------------------------------------------------------------------------------------

def test_outlet_cleans_only_the_newest_assistant_message(case):
    flt = case.mod.Filter()
    body = {"messages": [
        {"role": "assistant", "content": f"**[{case.a}]** old"},
        {"role": "user", "content": f"**[{case.a}]** mine"},
        {"role": "assistant", "content": f"**[{case.b}]** new"},
    ]}
    run(flt.outlet(body))
    assert [m["content"] for m in body["messages"]] == [f"**[{case.a}]** old", f"**[{case.a}]** mine", f"[{case.b}] new"]


def test_outlet_list_content_and_non_assistant_last(case):
    flt = case.mod.Filter()
    body = {"messages": [{"role": "assistant", "content": [{"type": "text", "text": f"`[{case.b}]` oh"}]}]}
    run(flt.outlet(body))
    assert body["messages"][0]["content"][0]["text"] == f"[{case.b}] oh"
    body = {"messages": [{"role": "user", "content": f"**[{case.a}]**"}]}
    run(flt.outlet(body))
    assert body["messages"][0]["content"] == f"**[{case.a}]**"
