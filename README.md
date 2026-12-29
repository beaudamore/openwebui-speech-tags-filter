# Speech Tags Filters for Open WebUI

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![OpenWebUI](https://img.shields.io/badge/Open_WebUI-Filter-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

Two [Open WebUI](https://github.com/open-webui/open-webui) filters, one per TTS engine. Each gives a chat that
engine's inline tag vocabulary, so the model writes tags the TTS performs when the reply is read aloud. Use the one that
matches the TTS Open WebUI is pointed at; a model should have only one of them.

| Filter file | Function name | For | Tags | Version |
|---|---|---|---|---|
| [`filter/chatterbox_speech_tags_filter.py`](filter/chatterbox_speech_tags_filter.py) | Speech Delivery Tags | Chatterbox-Turbo TTS (port 8187 on this setup) | 8 tone + 9 sound, such as `[happy]` `[sigh]` | 1.2.0 |
| [`filter/ming_speech_tags_filter.py`](filter/ming_speech_tags_filter.py) | Ming Speech Tags | Ming-3.0-TTS (port 8192 on this setup) | 14 sound, such as `[Sigh]` `[Laughter]` | 1.0.0 |

## Author

**Beau D'Amore**
[www.damore.ai](https://www.damore.ai)

## Table of Contents

- [What it does](#what-it-does)
- [The tags](#the-tags)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration (Valves)](#configuration-valves)
- [Verification](#verification)
- [One source for the paragraph](#one-source-for-the-paragraph)
- [Why append, not prepend](#why-append-not-prepend)
- [Tests](#tests)
- [Project structure](#project-structure)
- [History](#history)
- [License](#license)

## What it does

Each filter is a standard Open WebUI **Function** of type *filter* with an `inlet`, a `stream` hook and an `outlet`.
Each file is self-contained, because Open WebUI installs a function as one pasted file. The two work the same way;
where they differ it is said below. Examples use the Chatterbox tag `[sigh]`; for Ming read `[Sigh]`.

**Inlet**, on every chat request:

1. If the first message is a system message and does not already contain the paragraph, the paragraph is appended to it
   after a blank line. String content and list-of-parts content are both handled; for a list, the paragraph is added
   once, to the last text part.
2. If there is no system message, one is inserted at the top with the paragraph as its content.
3. If the paragraph is already present (exact text), nothing is added. The filter never adds it twice.

**Stream and outlet**, on every reply: a known tag the model wrapped in markdown is put back to plain text, because
formatting changes the characters the TTS receives. `**[sigh]**`, `*[sigh]*`, `***[sigh]***`, `__[sigh]__`, `_[sigh]_`,
`` `[sigh]` `` and `[sigh](...)` all become `[sigh]`; the Chatterbox filter also unwraps `[sigh][ref]`. Only that
filter's own tags are matched, in their exact spelling. A tag inside a longer bold span (`**[sigh] I am tired.**`) is not
unwrapped. See [Known limits](#known-limits).

- `stream` does this chunk by chunk while the reply is being written. A marker or tag can arrive split across chunks, so
  the end of the text that could still become a wrapped tag is held back until the next chunk settles it (at most 160
  characters, per chat id and message id) and released when a chunk carries a finish reason or a tool call. It acts on
  chat-completions chunks (those with `choices`) only.
- `outlet` does the same to the `content` of the finished reply, the newest assistant message only.

There is no per-user setting. Apart from this unwrapping, replies are not changed; the TTS reads the tags the model writes.

### Known limits

Both filters:

- `outlet` cleans `content` but not the message's `output` field.
- Text held back by `stream` is not released when a reply is stopped without a finish chunk.
- A link target longer than 160 characters after a tag is not unwrapped while streaming, only by `outlet`.
- A parenthesis directly after a tag is removed as if it were a link target: `[sigh](softly) x` becomes `[sigh] x`.

Chatterbox filter only (found in review on 2026-12-28, present in 1.2.0, not fixed):

- Markdown on both sides of a plain tag is paired across it: `**Hello** [sigh] **World**` becomes `**Hello[sigh]World**`.
- A bracket directly after a tag is removed as if it were a link reference: `[laugh][sigh] ok` becomes `[laugh] ok`.

Ming filter only:

- Tags are matched in exact case. `**[sigh]**` is left as written, and a lower-case `[sigh]` is not corrected to `[Sigh]`.
- A wrapper is only unwrapped when the marker touches the tag on both sides and no letter, digit or other marker
  touches the wrapper on the outside. `** [Sigh] **`, `**[Sigh]**word` and nested mixed markers (`` **`[Sigh]`** ``,
  `**_[Sigh]_**`) are left as written. This is what keeps `**Hello** [Sigh] **World**` and
  `*He pauses.* [Sigh] *"Fine."*` intact.
- A link target that contains a parenthesis is cut at the first `)`: `[Sigh](http://a/b_(c))` becomes `[Sigh])`.

## The tags

In each file the tags are defined once, and the default paragraph and the unwrapping are both built from that list.

**Chatterbox** (`TONE_TAGS` and `SOUND_TAGS`). The tags are tokens in Chatterbox-Turbo's tokenizer (`added_tokens.json`
of the model). The list comes from the Unreal project's `SpeechTags.h`.

| Kind | Tags | Placement |
|---|---|---|
| Tone | `[angry]` `[fear]` `[surprised]` `[happy]` `[sarcastic]` `[crying]` `[dramatic]` `[whispering]` | start of a sentence, one per sentence |
| Sound | `[chuckle]` `[laugh]` `[sigh]` `[gasp]` `[groan]` `[cough]` `[sniff]` `[shush]` `[clear throat]` | where the sound happens |

**Ming** (`SOUND_TAGS`). The 14 inline tags of Ming-3.0-TTS, spelled with its capitals and hyphens. Ming has no inline
tone tags, so the paragraph teaches sounds only.

| Kind | Tags | Placement |
|---|---|---|
| Sound | `[Breathing]` `[Cough]` `[Sigh]` `[Laughter]` `[Uhm]` | where the sound happens |
| Surprise | `[Surprise-ah]` `[Surprise-oh]` | where the sound happens |
| Displeasure | `[Dissatisfaction-hnn]` | where the sound happens |
| Agreement | `[Confirmation-en]` | where the sound happens |
| Question | `[Question-ei]` `[Question-ah]` `[Question-en]` `[Question-oh]` `[Question-huh]` | where the sound happens |

Both default paragraphs tell the model to use at most two tags per reply, only when the feeling or sound is real, never
to invent other tags, and to write them as plain text (no bold, italics, code or link), since formatting would change the
characters the TTS receives. The Ming paragraph also asks for the exact spelling, capitals included. The stream hook and
the outlet unwrap a tag the model formatted anyway.

## Requirements

- Open WebUI 0.11 or newer (written against 0.13).
- No extra Python packages.
- The matching TTS reachable by Open WebUI for the tags to be performed: Chatterbox-Turbo (port 8187 on this setup) or
  Ming-3.0-TTS (port 8192 on this setup). The filters themselves make no network calls.

## Installation

In Open WebUI 0.13:

1. **Admin Panel → Functions → +** (New Function).
2. Paste the contents of one filter file. The editor derives the id from the title: `speech_delivery_tags` for
   [`filter/chatterbox_speech_tags_filter.py`](filter/chatterbox_speech_tags_filter.py), `ming_speech_tags` for
   [`filter/ming_speech_tags_filter.py`](filter/ming_speech_tags_filter.py). Save.
3. Enable the function (its toggle in the Functions list).
4. Choose the scope. **Global** (the function's menu in the Functions list) runs it for every model, and a Global filter
   cannot be switched off per model: the model editor's Filters list can only add filters, never remove a Global one
   (`get_model_filter_ids` in `backend/open_webui/utils/filter.py`, 0.13). If some models must stay without it (job
   runners, the memory manager), leave Global off and tick the filter per model under **Workspace → Models →
   (model) → Filters**. Never enable both filters for the same model: the model would be taught two tag sets and the TTS
   performs only its own.

The function is stored in Open WebUI's database. Updating means pasting the new file over the old content in the same
function; valves keep their values.

## Configuration (Valves)

| Valve | Default | Meaning |
|---|---|---|
| `priority` | `0` | Filter order, lower first. |
| `paragraph` | the tag paragraph (see the source) | Text appended to the end of the system prompt. Empty = the filter does nothing. |

## Verification

1. Ask for something with feeling, for example a short story. A reply should contain a tag such as `[happy]` or `[sigh]`
   (Chatterbox) or `[Sigh]` or `[Laughter]` (Ming) in plain text.
2. With Open WebUI's log level at debug, the request logged for that chat shows the paragraph at the end of the system
   message.
3. Play the reply with read-aloud. The TTS server's log shows the request, and the tag is performed rather than spoken
   as a word.

## One source for the paragraph

If the same paragraph was pasted into **Settings → General → System Prompt** (the user-level system prompt) before this
filter existed, remove it there once the filter is Global. The filter checks for the exact text and will not add a second
copy while the user-level copy is identical, but two places holding the same text drift apart as soon as one is edited.
Keep the filter as the one source.

## Why append, not prepend

The paragraph is static text added at the end of the system prompt as it stands when filters run (model prompt, then the
user or chat prompt). Open WebUI puts a few things after the filters (code-interpreter and skills text are appended behind
the paragraph, the call-mode voice template goes in front), so the paragraph is not literally the last text, but everything
before it stays byte-identical from turn to turn, so the llama.cpp prompt cache keeps its prefix and only the new turn
is processed. The cache matches from the first token, so text added at the start of the prompt is the most expensive place
to change anything; the filter only ever appends, and the paragraph itself never changes unless the valve is edited.

## Tests

Offline tests of the inlet, the unwrapping, the stream hold-back and the outlet. What both filters do the same way is
tested once and run against each file; the rest is in one file per filter. They need only `pydantic` and `pytest`; no
server, no model, no database.

```
python3 -m pytest tests -q
```

## Project structure

```
openwebui-speech-tags-filter/
  filter/chatterbox_speech_tags_filter.py   the Chatterbox-Turbo filter (paste into Open WebUI)
  filter/ming_speech_tags_filter.py         the Ming-3.0-TTS filter (paste into Open WebUI)
  tests/helpers.py                          loads both filter files, stream helpers
  tests/test_shared.py                      behaviour both filters share, run once per filter
  tests/test_chatterbox.py                  Chatterbox-only behaviour
  tests/test_ming.py                        Ming-only behaviour
  README.md                                 this file
  history.md                                version history
  LICENSE                                   MIT
```

## History

Version history is in [history.md](history.md).

## License

MIT.
