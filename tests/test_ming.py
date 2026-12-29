"""Offline tests of what only filter/ming_speech_tags_filter.py does. Shared behaviour is in test_shared.py."""
import random

import pytest

from helpers import ming as mod, stream_all

TAGS = (
    "Breathing", "Cough", "Sigh", "Laughter", "Surprise-ah", "Surprise-oh", "Dissatisfaction-hnn", "Uhm",
    "Confirmation-en", "Question-ei", "Question-ah", "Question-en", "Question-oh", "Question-huh",
)


def test_fourteen_tags_exactly_as_ming_spells_them():
    assert mod.SOUND_TAGS == TAGS


def test_paragraph_has_no_tone_tags_and_asks_for_exact_spelling():
    assert "tone" not in mod.DEFAULT_PARAGRAPH
    assert "exactly as listed, capitals included" in mod.DEFAULT_PARAGRAPH


@pytest.mark.parametrize("tag", TAGS)
def test_unwrap_every_tag(tag):
    assert mod.unwrap_tags(f"Well **[{tag}]** yes, `[{tag}]`.") == f"Well [{tag}] yes, [{tag}]."


@pytest.mark.parametrize("text", ["**[sigh]** lower case", "**[SIGH]** upper case", "**[Surprise-Ah]** mixed"])
def test_matching_is_exact_case(text):
    assert mod.unwrap_tags(text) == text


# Markdown either side of a plain tag belongs to the words around it, not to the tag.
@pytest.mark.parametrize("text", [
    "**Hello** [Sigh] **World**",
    "**Hello**\n\n[Sigh]\n\n**World**",
    "* [Sigh] *really* tired",
    "`a`[Sigh]`b`",
    "**\n[Sigh]\n**",
    "word**[Sigh]**word",
    '*He pauses.* [Sigh] *"Fine."*',
    '**Hello.** [Sigh] **"World"**',
    "*Oh!* [Laughter] *...sure.*",
    "`foo()` [Sigh] `--bar`",
    "** [Sigh] **",
    "* [Sigh] *",
])
def test_markdown_next_to_a_plain_tag_is_left_alone(text):
    assert mod.unwrap_tags(text) == text


# A bracket after a tag is a second tag or a citation, never a link target.
@pytest.mark.parametrize("text", ["[Laughter][Sigh] ok", "[Sigh][1] ok", "**[Laughter]**[Sigh]", "[Sigh][ref] ok"])
def test_bracket_after_a_tag_is_kept(text):
    expected = text.replace("**[Laughter]**", "[Laughter]")
    assert mod.unwrap_tags(text) == expected


def test_link_inside_a_wrapper_is_fully_unwrapped():
    assert mod.unwrap_tags("**[Sigh](http://x)** ok") == "[Sigh] ok"


STREAM_TEXTS = [
    "Hello **[Sigh]** there.",
    "**Hello** [Sigh] **World**",
    "**Hello**\n\n[Sigh]\n\n**World**",
    "* [Sigh] *really* tired\n* [Cough] *again*",
    "`a`[Sigh]`b` and `[Sigh]` and ``[Sigh]``",
    "[Laughter][Sigh] ok [Sigh][1] ok",
    "**[Laughter]**[Sigh] and **[Sigh]**[Cough]** end",
    "[Sigh](softly) x [Sigh](http://x)(y) z",
    "**[Sigh](http://x)** and ** [Uhm] ** and ***[Surprise-ah]***",
    "****[Sigh]**** a*[Sigh]* word**[Sigh]**word _[Question-huh]_ __[Dissatisfaction-hnn]__",
    "**[Sigh]**x **[Sigh]_ *[Sigh]** `[Sigh]",
    "snake_case_[Sigh]_name and 2*[Sigh]*3 and [sigh] and **[Sig]**",
    "[Sigh]\n(not a link) **bold** [link](http://x) [Surprise-",
    "**[Confirmation-en]**",
    "[Question-oh](",
    "end with marker **",
    '*He pauses.* [Sigh] *"Fine."* and **Hello.** [Sigh] **"World"**',
    "*Oh!* [Laughter] *...sure.* `foo()` [Sigh] `--bar`",
    "* [Sigh] *\n** [Cough] ** `[Uhm]` *[Sigh]*",
]


@pytest.mark.parametrize("text", STREAM_TEXTS)
def test_stream_gives_the_same_text_as_unwrap_for_any_chunk_split(text):
    rng = random.Random(text)
    expected = mod.unwrap_tags(text)
    splits = [[c for c in text]]
    for _ in range(300):
        cuts = sorted(rng.sample(range(1, len(text)), rng.randint(0, min(8, len(text) - 1))))
        splits.append([text[a:b] for a, b in zip([0] + cuts, cuts + [len(text)])])
    for pieces in splits:
        flt = mod.Filter()
        assert stream_all(flt, pieces) == expected, pieces
        assert flt._held == {} and flt._shown == {}


def test_stream_remembers_the_character_before_a_marker():
    flt = mod.Filter()
    assert stream_all(flt, ["word", "**[Sigh]**", " x"]) == "word**[Sigh]** x"


def test_stream_drops_its_state_when_the_reply_finishes():
    flt = mod.Filter()
    stream_all(flt, ["a ", "**[Sigh]**"])
    assert flt._held == {} and flt._shown == {}
