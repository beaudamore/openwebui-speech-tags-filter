# Speech tags filters: history

- **2026-12-28**: `filter/speech_tags_filter.py` renamed to `filter/chatterbox_speech_tags_filter.py`, content unchanged
  (still 1.2.0). New `filter/ming_speech_tags_filter.py` **1.0.0** for Ming-3.0-TTS: its 14 sound tags, no tone tags,
  same inlet, stream hook and outlet. Unlike the Chatterbox filter it does not pair markdown across a plain tag and does
  not treat a bracket after a tag as a link reference. Tests split into shared, Chatterbox-only and Ming-only files.

Chatterbox filter versions:

- **1.2.0** (2026-11-10): adds the `stream` hook. It unwraps markdown around a known tag chunk by chunk while the reply
  streams, holding back a possible partial tag per chat id and message id. The outlet alone only fixed the text after
  the reply completed.
- **1.1.0** (2026-11-10): adds the `outlet`. It unwraps bold, italics, code and links around the 17 known tags in the
  newest assistant message, because the model wrote `**[whispering]**` despite the paragraph's plain-text sentence. The
  tag lists move into `TONE_TAGS` and `SOUND_TAGS`; the paragraph text is unchanged.
- **1.0.0** (2026-11-04): first version. Inlet-only; appends the delivery-tag paragraph to the system prompt, or adds a
  system message with it; idempotent on exact text.
