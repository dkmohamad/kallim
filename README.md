# Kallim

Arabic learning toolkit. Turns authentic material (lesson recordings, notes,
YouTube and podcast transcripts) into audio to listen to and practise with, Anki
cards to drill, and a structured chunk bank (`chunks.csv`) behind them.

## What do you want to do?

| I want to… | Do | Get |
|---|---|---|
| Hear any text read aloud | `uv run kallim speak <file> --render` | An MP3 of exactly what is written, beside it |
| Practise a topic from my chunk library | `uv run kallim compose --topic <topic>`, then `uv run kallim speak <its text> --render` | English, time to say it, then the Arabic, chunk by chunk |
| Practise what I'm learning in Anki | `uv run kallim compose --anki`, then `uv run kallim speak <its text> --render` | The same, from the cards in learning or a young review |
| Read and listen to a lesson as a clean conversation | Put its one recording in a folder at the top of the Arabic shared drive, with the date (`2026-12-27`) in the folder's name, for the daily cloud task | In that folder: the clean transcript in Arabic and English, the same conversation as an Arabic-only two-voice MP3, the lesson's own audio and its raw transcript |
| Clean a raw transcript I already have | `/clean-transcript <file>` | The same clean transcript, beside the raw one |
| Listen to a clean transcript | `uv run kallim script <file> --render` | The two-voice MP3, beside it |
| Mine a lesson's corrections for vocab | `/distil-lesson <raw transcript>` | New rows in `chunks.csv`, uncommitted, for you to review |
| Get a raw transcript of a recording | `uv run kallim transcribe <recording>` | A text file with each speaker marked, and an MP3, both in `transcripts/` |
| Grow or check the chunk bank | `/extract-vocab <source>`, `/review-chunks` | New rows in `chunks.csv`, uncommitted, for you to review |
| Drill cards | `uv run kallim anki` | An Anki deck (`.apkg`) to import |

The files in a lesson's folder have plain names (`transcript.txt`,
`conversation.mp3`), because the folder says which lesson it is. Two of them are
about the lesson:

- **`METADATA.txt`** has the lesson's status, and the date copied from the folder's
  name. The status is `waiting`, `done`, `failed` or `not a lesson`. The daily task
  sets it, and takes the oldest lesson that is waiting. A lesson without this file
  is waiting.
- **`NOTES.txt`** is free text. The task writes what was unclear or went wrong, and
  adds to anything you have already written there.

Edit either as plain text: opened with Google Docs, it can become a second file.

To have a lesson done again, delete its `METADATA.txt`, its clean transcript and its
conversation MP3. To have only the conversation voiced again, keep the transcript.
The raw transcript is reused, and a lesson without one is paid for again.

A folder is skipped, and the task's report says why, if it has no date, a
`METADATA.txt` without exactly one of those statuses, two copies of one of these
files, a Google Doc in place of one, or two recordings and nothing made from them
yet.

## What a text sounds like

`kallim speak` reads every line of a plain text file, in order. The text decides
everything you hear:

| In the text | What you hear |
|---|---|
| A line whose first letter is Arabic | The Modern Standard Arabic voice |
| A line whose first letter is Latin | The English voice |
| A label at the start: `المعلِّمة:`, `ديفيد:`, `Iraqi:`, `Egyptian:`, `MSA:` or `English:` | That voice, for the Arabic on this line and after it, until another label or two blank lines. `English:` is for its own line only. The label isn't said |
| A line with no letters, such as a year | The voice of the line before it |
| Blank lines | 0.8 seconds of silence for each one. Lines with none between them get 0.8 too. A line with no letter or number, such as `---`, counts as blank |

So to hear only the Arabic, take the English lines out. To practise saying something,
put its English first and leave three blank lines after each line. In a text
spaced like that, label every Arabic line that needs another voice than the Modern
Standard Arabic one.

A text with one of these labels is refused if another line looks like a mistyped one,
which would be read out: an unvowelled Arabic word before a colon, English before a
colon with Arabic after it, or a speaker's name with no colon, unless the name ends in
a vowel mark or punctuation. In a text with none, a colon is just a colon.

`speak` doesn't check the Arabic. Write numbers in words, because the voice misreads
digits; the rest of the rules are in [DESIGN.md](DESIGN.md#rules-for-arabic-content).

## Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- ffmpeg (`sudo apt install ffmpeg` or `brew install ffmpeg`)
- An ElevenLabs API key and voice ids (see [Configuration](#configuration))

## Setup

```bash
uv sync
cp .env.example .env   # then add your API key and voice ids
npm install            # once per clone: the commit-message and pre-push hooks
```

What those hooks run, and why uv stays the toolchain, is in
[CLAUDE.md](CLAUDE.md#commits).

## Commands

```bash
# Any text → an MP3 beside it, <name>-spoken.mp3 (dry run unless --render)
uv run kallim speak article.txt
uv run kallim speak article.txt --render

# Chunks → a text to speak, in output/ (free)
uv run kallim compose                         # every topic in chunks.csv, a text each
uv run kallim compose --topic dining          # one topic
uv run kallim compose --anki                  # the cards being learned in Anki
uv run kallim compose --input egyptian.csv    # the other bank

# Anki deck
uv run kallim anki
uv run kallim anki --section dining           # one topic
uv run kallim anki --dry-run                  # what it would cost; nothing spent
uv run kallim anki --no-audio                 # text-only cards, no API calls

# A clean transcript → two-voice Arabic MP3 beside it (dry run unless --render)
uv run kallim script transcripts/lesson.txt
uv run kallim script transcripts/lesson.txt --render

# A lesson recording, audio or video → MP3 and raw transcript (bills ElevenLabs)
uv run kallim transcribe lesson.mp4

# A lesson in the shared drive (only in the cloud environment)
uv run kallim fetch                           # oldest waiting lesson → a local folder
uv run kallim push <folder>                   # its new files → the lesson's own folder
uv run kallim push <folder> --status done     # the same, then set its status

# The chunk bank
uv run kallim harvest scratch/vocab_pairs.csv # dedup, id, validate, append, lint
uv run kallim lint                            # or: uv run kallim lint egyptian.csv
uv run kallim tags                            # the registered topics

# Housekeeping
uv run kallim prune                           # orphaned audio; --apply deletes
uv run kallim voices                          # voice ids on your account
```

`transcribe` writes to `transcripts/` by default, which is gitignored because
lessons are private. It won't overwrite an existing transcript: use `--output`
for another recording with the same name, or `--force` to pay again and replace
it. `/clean-transcript` and `/distil-lesson` read that file.

`--force` (on `speak`, `anki` and `script`) re-synthesises everything and
bills it all again. It's almost never what you want: see
[Output](#output) for when the cache is wrong.

## Output

Each `compose` or `anki` run creates one timestamped directory under `output/`, flat:

```text
output/
└── 20260603_141523/
    ├── greetings.txt            # a topic, ready for kallim speak
    └── smalltalk.txt
```

`anki` puts `kallim_arabic.apkg` and `generate.log` in a directory of its own.

`speak` and `script` write their MP3 beside the text instead.

Clip audio is **content-addressed**: each side of a chunk is cached in `audio/`
(or `audio-scripts/`, if `speak` said it first) as `<content-hash>.mp3`, the hash of its voice and text. A present file is
therefore correct by construction. Editing a chunk's English or Arabic changes
the hash, so the next run synthesises only the changed side and leaves the old
file behind; identical text shares one file. The hash doesn't cover the voice
id in `.env`, the model, or any voice setting, so changing one of those needs
`--force`. [DESIGN.md](DESIGN.md#speech-rate) has the detail. It
also covers speech rate, which nothing in this repo sets.

Bracketed notes in a row's text that are for the reader, such as `(lit. …)`
or `(n.)`, are shown but not said; cues such as `(female)` are said.
[DESIGN.md](DESIGN.md#what-the-voice-says) has the rule.

Removing or editing a row leaves orphaned clips. `uv run kallim prune` lists
those in `audio/` and `--apply` deletes them. Anki cards for deleted rows are **not** removed
this way; see [Removing vocabulary](#removing-vocabulary).

## Data model

The source of truth is `chunks.csv`, one chunk per row:

```csv
id,arabic,english,register,topic,priority
0dc7e80b,السلام عليكم,Hello / Peace be upon you,egyptian,greetings,normal
```

### Topic

**`topic`** is what the chunk is *about*: one slug, lowercase with underscores,
**registered** in `TOPICS` (`src/kallim/model.py`). Adding one costs a line there.

It's checked rather than free because an unregistered value is far more often a
typo than a new dossier, and an unnoticed typo silently splits a section, drops
rows from `--section`, and opens a second Anki namespace. `kallim harvest` fails
loudly on one, naming the topic and saying what to do.

**What is *not* a column:** which topic you are currently studying. That is a
property of the syllabus, not of a chunk: `--section history` is how you drill
it, and when the focus moves nothing about a row changes.

Nor is "I need to learn this" a column. The CSV owns **content** and Anki owns
**scheduling state** ([DESIGN.md](DESIGN.md#single-source-of-truth)); flagging a
card is Anki's job and is never synced back. `priority` is a different kind of
claim, true of the chunk whether or not you know it yet, so it belongs here; the
[chunk rubric](rubrics/chunks.md#4-priority) defines it.

`kallim lint` validates a whole bank. Per row: the register and priority must be
enum members and the topic must be registered. Across rows: no duplicate ids, and no
two rows whose Arabic folds to the same identity once diacritics are stripped.
That check lives in lint rather than in harvest because a row can reach the bank
by several routes, and a check guarding only one of them guards nothing.

It doesn't judge whether the topic is *right*; that's
[`/review-chunks`](#claude-code-skills).

### The two banks

| File | What it is |
|---|---|
| `chunks.csv` | MSA. The live bank: drilled, rendered, added to. |
| `egyptian.csv` | Egyptian, frozen. Kept for **reception** (songs, media, a future trip), not production. |

`compose`, `anki` and `lint` default to `chunks.csv`; reach the frozen bank
with `--input egyptian.csv` (or as `lint`'s argument).

`kallim prune` reads **both**, so freezing a bank never makes its audio look
orphaned. Every new clip that `speak` or `script` makes is
cached apart in `audio-scripts/`, which prune never walks.

## Adding vocabulary

Chunks come from **authentic** Arabic only: a teacher's own phrases or entries
you captured yourself. Nothing is synthesised, and there's one way in:

1. **Source:** a **clean** lesson transcript (a local file or a Notion
   page), the Notion *Arabic — Scratchpad* page, or another text file.
2. **Extract:** [`/extract-vocab <source>`](#claude-code-skills). A Sonnet sub-agent pulls the
   teacher-said and teacher-corrected chunks, assigns each a register and topic,
   and writes `scratch/vocab_pairs.csv`.
3. **Harvest:** `uv run kallim harvest` dedups against `chunks.csv` (ignoring
   diacritics), assigns ids, validates, appends the survivors and lints the
   result. No API calls, no invented text.
4. **Review:** the rows are in `chunks.csv` **uncommitted**, so `git diff` is the
   review surface. `/review-chunks --new` puts the judgement agent over them;
   `git checkout chunks.csv` throws a bad batch away.
5. **Commit** when the diff reads right, then `anki` or `compose` as needed.

[`/distil-lesson`](#claude-code-skills) feeds the same harvest from a recording's
corrections.

## Anki workflow

The deck is a disposable render target: `chunks.csv` is the source of truth and
Anki owns scheduling state. You can re-export and re-import at any time.

### Importing

1. `uv run kallim anki`.
2. In Anki desktop, **File > Import** the `.apkg` from the latest run directory.

- **New cards** (ids Anki hasn't seen) are added.
- **Existing cards** keep their review history, intervals and ease. If you
  changed a row's English or Arabic, the card's content updates.
- **No duplicates:** each note's id is derived from the chunk's `id`.
- **Tags** follow the current `topic` and `priority`.

### Removing vocabulary

Deleting a row from `chunks.csv` leaves two things behind:

- **The Anki card.** genanki and Anki only ever *add or update* notes, so a
  removed chunk's card stays in your collection until you delete it by hand
  (search its English, Arabic or tag). That is unlikely to be automated:
  deleting cards from a collection Anki owns isn't the CSV's business.
- **Its cached audio** in `audio/`, which `kallim prune --apply` clears.

### Troubleshooting: duplicate or orphaned tags in AnkiDroid

If tags appear both as a flat list and as a nested tree (e.g. `cafe` and
`topic::cafe`), stale tags from an earlier import need clearing. From the deck
list, open the three-dot menu at the top right and choose **Check → Check
database**. That removes tags no longer attached to any note.

## Configuration

API keys **and voice ids** live in `.env` (gitignored); see `.env.example`:

```ini
ELEVENLABS_API_KEY=...

ELEVENLABS_VOICE_ENGLISH=...    # the bank voices: English, and one per register
ELEVENLABS_VOICE_EGYPTIAN=...
ELEVENLABS_VOICE_MSA=...
ELEVENLABS_VOICE_IRAQI=...

ELEVENLABS_VOICE_TEACHER=...    # the two lesson-conversation voices
ELEVENLABS_VOICE_DAVID=...
```

One convention, `ELEVENLABS_VOICE_<MEMBER>`, covers both: a `Register` picks a
bank voice and a `Speaker` picks a conversation voice. `speak` needs only the voices
of the clips it has to make. A missing one is reported up front, naming the variable, rather than failing part-way through a paid run.
`uv run kallim voices` lists the voice ids on your account.

`kallim fetch` and `kallim push` need `DRIVE_ID`, the Arabic shared drive's id.
They run only in the cloud environment, which sets it and adds the Google login.
[DEPLOYMENT.md](DEPLOYMENT.md) says how that environment and the daily task are set up.

## Claude Code skills

The skills live in `.claude/skills/`. Which one to reach for is the table at
[the top](#what-do-you-want-to-do); this is what each does.

| Skill | Invocation | What it does |
|-------|------------|--------------|
| **distil-lesson** | `/distil-lesson <raw transcript>` | Harvests vocab candidates from the corrections in one lesson's **raw** transcript, where the learner's broken attempts still show. |
| **clean-transcript** | `/clean-transcript <file>` | Turns a raw lesson transcript into a flowing, vocalised, bilingual conversation to read and listen to, and has a review agent check it. `extract-vocab` reads these. |
| **extract-vocab** | `/extract-vocab <source>` | Mines authentic chunks from a clean transcript, the Scratchpad or a text file, then `kallim harvest` appends them to `chunks.csv`, uncommitted. |
| **review-chunks** | `/review-chunks --topic history` | Audits a slice of a bank for what `kallim lint` can't judge: drifted topic, unearned priority, a gloss that doesn't match, frames trapped in sentences, cards too long to drill. Proposes with reasons; never edits a bank. |

The rules for a [clean transcript](rubrics/transcript.md) and a
[good chunk](rubrics/chunks.md) are in `rubrics/`. The skills write to them, and
the review agents in `.claude/agents/` check against them.

Commits follow the public commit policy in `@casomoltd/tooling` (`docs/commit.md`),
and this repo's hooks enforce it.
