# Speech Delivery Tags Filter for Open WebUI

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![OpenWebUI](https://img.shields.io/badge/Open_WebUI-Filter-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

An [Open WebUI](https://github.com/open-webui/open-webui) filter that gives every chat the Chatterbox-Turbo
delivery-tag vocabulary, so the model writes tags like `[happy]` or `[sigh]` that the Chatterbox-Turbo TTS on port 8187
performs when the reply is read aloud.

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
- [Project structure](#project-structure)
- [Changelog](#changelog)
- [License](#license)

## What it does

The filter is a standard Open WebUI **Function** of type *filter* with an `inlet` only. On every chat request:

1. If the first message is a system message and does not already contain the paragraph, the paragraph is appended to it
   after a blank line. String content and list-of-parts content (each text part, the same way Open WebUI's own
   `update_message_content` in `backend/open_webui/utils/misc.py` treats it) are both handled.
2. If there is no system message, one is inserted at the top with the paragraph as its content.
3. If the paragraph is already present (exact text), nothing is added. The filter never adds it twice.

There is no `outlet` and no per-user setting. Replies are not changed; the TTS reads the tags the model writes.

## The tags

The tags are the tokens in Chatterbox-Turbo's tokenizer. The list comes from the Unreal project's `SpeechTags.h`.

| Kind | Tags | Placement |
|---|---|---|
| Tone | `[angry]` `[fear]` `[surprised]` `[happy]` `[sarcastic]` `[crying]` `[dramatic]` `[whispering]` | start of a sentence, one per sentence |
| Sound | `[chuckle]` `[laugh]` `[sigh]` `[gasp]` `[groan]` `[cough]` `[sniff]` `[shush]` `[clear throat]` | where the sound happens |

The default paragraph tells the model to use at most two tags per reply, only when the feeling is real, never to invent
other tags, and to write them as plain text (no bold, italics, code or link), since formatting would change the
characters the TTS receives.

## Requirements

- Open WebUI 0.11 or newer (written against 0.13).
- No extra Python packages.
- A Chatterbox-Turbo TTS reachable by Open WebUI (port 8187 on this setup) for the tags to be performed. The filter itself
  makes no network calls.

## Installation

In Open WebUI 0.13:

1. **Admin Panel → Functions → +** (New Function).
2. Paste the contents of [`filter/speech_tags_filter.py`](filter/speech_tags_filter.py). The editor derives the id from
   the title (`speech_delivery_tags`); type `speech_tags` into the ID field before saving if you want the short id. Save.
3. Enable the function (its toggle in the Functions list).
4. Choose the scope. **Global** (the function's menu in the Functions list) runs it for every model, and a Global filter
   cannot be switched off per model: the model editor's Filters list can only add filters, never remove a Global one
   (`get_model_filter_ids` in `backend/open_webui/utils/filter.py`, 0.13). If some models must stay without it (job
   runners, the memory manager), leave Global off and tick Speech Delivery Tags per model under **Workspace → Models →
   (model) → Filters**.

The function is stored in Open WebUI's database. Updating means pasting the new file over the old content in the same
function; valves keep their values.

## Configuration (Valves)

| Valve | Default | Meaning |
|---|---|---|
| `priority` | `0` | Filter order, lower first. |
| `paragraph` | the tag paragraph (see the source) | Text appended to the end of the system prompt. Empty = the filter does nothing. |

## Verification

1. Ask for something with feeling, for example a short story. A reply should contain a tag such as `[happy]` or `[sigh]`
   in plain text.
2. With Open WebUI's log level at debug, the request logged for that chat shows the paragraph at the end of the system
   message.
3. Play the reply with read-aloud. The Chatterbox log on 8187 shows the request, and the tag is performed rather than
   spoken as a word.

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

## Project structure

```
openwebui-speech-tags-filter/
  filter/speech_tags_filter.py   the filter (paste into Open WebUI)
  README.md                      this file
  LICENSE                        MIT
```

## Changelog

- **1.0.0** (2026-11-04): first version. Inlet-only; appends the delivery-tag paragraph to the system prompt, or adds a
  system message with it; idempotent on exact text.

## License

MIT.
