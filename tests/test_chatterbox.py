"""Offline tests of what only filter/chatterbox_speech_tags_filter.py does. Shared behaviour is in test_shared.py."""
from helpers import chatterbox as mod


def test_seventeen_tags():
    assert len(mod.TONE_TAGS) == 8 and len(mod.SOUND_TAGS) == 9
    assert mod.ALL_TAGS == mod.TONE_TAGS + mod.SOUND_TAGS


def test_unwrap_two_word_tag():
    assert mod.unwrap_tags("Well **[clear throat]** yes.") == "Well [clear throat] yes."


def test_unwrap_reference_link():
    assert mod.unwrap_tags("[whispering][ref] Come closer.") == "[whispering] Come closer."


def test_padded_wrapper_is_unwrapped():
    # Chatterbox filter only: the Ming filter requires the marker to touch the tag.
    assert mod.unwrap_tags("** [whispering] ** Come closer.") == "[whispering] Come closer."
