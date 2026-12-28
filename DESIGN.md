# Kallim — Design Spec

Versioned spec for the personal Arabic learning tool, derived from a private
design doc. How to *use* it is in [README.md](README.md); this file says why it
is shaped the way it is.

---

## Guiding principle

The learning happens in the ear, the hand, and the mouth — not in the storage
layer. This tool reduces friction and consolidates scattered sources of truth.
Build the minimum that removes the "stuff everywhere" pain, then stop and use it.

---

## The problem it solves

Vocabulary gaps captured all over the place — daily-life gaps, lesson gaps,
notes in Drive/Docs/GitHub, recordings. No single source of truth. This is a
**capture and consolidation** problem, not a learning-algorithm problem.

---

## The split

| Layer       | Role                                    | Where                              |
|-------------|-----------------------------------------|------------------------------------|
| **Capture** | Scrappy inbox. Frictionless dumping.     | Notion page, Doc, voice note, etc. |
| **Store**   | Structured single source of truth.      | `chunks.csv` (version-controlled)  |
| **Study**   | Downstream [render targets](#render-targets). Disposable. | Spoken texts, lesson transcripts, lesson conversations, Anki deck |

Trying to make one system do all three is what felt unwieldy.

---

## The primitive: chunks, not words

A row is a **chunk** — a phrase with context, not an isolated word. You speak in
collocations, correctly inflected, with grammatical environment attached. Chunks
are mined from **authentic** sources — a teacher's own phrases (or ones she
corrected) and notes you captured yourself — never synthesised from bare word
lists.

---

## Data model

Flat CSV (`chunks.csv`). One chunk per row. Columns:

| Column         | Type     | Description                                                  |
|----------------|----------|--------------------------------------------------------------|
| `id`           | string   | Stable id per row (short hex, e.g. `7f3a1b2c`), assigned by `kallim harvest`. Anki keys each note on it; see [Anki](#2-anki-cards-with-audio-kallim-anki). |
| `arabic`       | string   | The chunk, full tashkeel for MSA, natural form for dialect.   |
| `english`      | string   | Gloss / translation.                                         |
| `register`     | enum     | `msa` / `egyptian` / `iraqi`                                 |
| `topic`        | string   | What the chunk is *about*: one registered slug. `TOPICS` ([src/kallim/model.py](src/kallim/model.py)) maps each to a description and is rendered by `kallim tags`; a value outside it is rejected on construction. Which topic is under current study is **not** a column — that is a syllabus question, answered by `--section`. |
| `priority`     | enum     | `high` for a chunk that is structurally high-leverage for building an argument (a frame, connector or stance marker), otherwise `normal`. A fact about the chunk, never learning state. The [chunk rubric](rubrics/chunks.md#4-priority) defines it. |

### Example

```csv
id,arabic,english,register,topic,priority
0dc7e80b,السلام عليكم,Hello / Peace be upon you,egyptian,greetings,normal
2b8c6e03,ممكن أشوف المنيو الأول؟,Can I see the menu first?,egyptian,dining,normal
8c1b3a5e,أَنَا أَتَعَلَّمُ اللُّغَةَ الْعَرَبِيَّةَ,I am learning Arabic,msa,language,normal
f3a6ec53,قَاتَلَ أَبْنَاؤُهُ مَعَهُ فِي المَعْرَكَةِ,His sons fought alongside him in battle,msa,history,normal
```

### The two banks

`chunks.csv` holds the live MSA bank — drilled, rendered, added to. `egyptian.csv`
holds the Egyptian rows, frozen: its job is **reception** (songs, media, a future
trip), not production, so it is out of the default scope.

`kallim prune` reads **both**, and a missing bank is an error rather than an empty
contribution — otherwise every key only that bank produces would look orphaned and
`prune --apply` would delete audio that is still wanted.

### Why CSV

- The data is a flat table — CSV *is* a flat table.
- Version-controlled in git (diffs are readable row-by-row).
- Editable in any spreadsheet app or text editor.
- Python stdlib `csv` module — no extra dependency.
- Trivial to export to/from Google Sheets if that's ever wanted.

---

## Single source of truth

The CSV owns **content**. Anki owns **scheduling state** ("do I know it") — and
that includes flagging a card as one you need to work on, which is why no flag is
ever synced back into the CSV. Never store a learning score in the CSV — that
recreates the original drift problem inside the solution.

---

## Rules for Arabic content

These hold for every piece of Arabic kallim handles, whichever skill or command
produces it. Skills link here rather than keeping their own copies.

- **Numbers in words, never digits, in any Arabic that will be voiced.** The
  voice misreads digits (`٧٦٢` or `762`); a year can come out in the wrong
  order. Write the number as it is said, with its case, e.g. `عَامَ سَبْعِمِئَةٍ
  وَاثْنَيْنِ وَسِتِّينَ` (hundreds, then units, then tens). Spell it `مِئَة`, not
  `مِائَة`, because the voice may sound the silent alif. The English side may
  keep digits.
- **Never name the teacher**, in any output: pages, scripts, audio, chunks,
  notes or filenames. She is `المعلِّمة` as a speaker and `يَا أُسْتَاذَة` in
  address. The repo is public and the lessons are not.
- **Dialect stays dialect.** Egyptian keeps its colloquial forms verbatim
  (`عايز`, `بكام`, `ما ينفعش`); never convert it to Fuṣḥā. In a dialect lesson
  the dialect *is* the target, not an error.
- **Speakers come from the content, not the labels.** Recording diarisation
  sometimes swaps `SPEAKER S1` and `S2`. The student is the one being corrected.
- **Nothing is spent before a dry run.** Every paid render is preceded by its
  dry run (`--dry-run`, or `kallim script` without `--render`), and its cost is
  reported first. **Never `--force` to fix one edit**: the cache already
  re-bills only what changed, and `--force` re-bills everything.

---

## ElevenLabs TTS

### Voice mapping

Voice ids are configuration, never content: the CSV stays pure, and
[README → Configuration](README.md#configuration) lists the variables. Two axes
select a voice:

- a chunk's `register` picks its Arabic voice, with one English voice beside
  them;
- a lesson conversation's `Speaker` picks the voice (see
  [Lesson conversations](#3-lesson-conversations-kallim-script) for why).

Adding a register or a speaker means adding one variable.

### Model

`eleven_multilingual_v2` — supports Arabic (both MSA and Egyptian dialect).

### Output format

`mp3_44100_128` (44.1 kHz, 128 kbps). Sufficient for speech.

### Speech rate

`ElevenLabsSynthesiser._tts` sends exactly four things: the text, the voice id,
the model and the output format. **No `voice_settings`, so no speed, stability
or style parameter is passed at all.** Delivery is therefore whatever each voice
has stored as its own default on the ElevenLabs side, and the place to change it
is their dashboard, not this repo.

Nor is anything slowed down afterwards. The only pydub operations in the
codebase are `_normalize` (gain to −20 dBFS) and concatenation with
`AudioSegment.silent()`. **No time-stretching anywhere.**

Two things make a lesson conversation *feel* slower than the speech actually is:
the 700 ms gap between sentences and the 1,600 ms gap at a section break
([src/kallim/script.py](src/kallim/script.py)), and fully vocalised Arabic, which gives the model every
short vowel to articulate and tends to draw out delivery relative to bare script.

The SDK does expose `VoiceSettings.speed`, so this is a one-line change if it is
ever wanted — **but read the cache warning below first.**

> **The cache can't see synthesis parameters.** A clip's name
> (`audio_key` in [src/kallim/model.py](src/kallim/model.py)) covers its voice and its
> words, but not the model, the output format or any voice setting. So changing the speed, swapping a voice id in `.env`, or
> moving to another model leaves every cached clip in place and silently wrong:
> the text didn't change, so nothing regenerates. Fixing that means `--force`
> and paying for the whole bank again — about 75,000 credits across both banks.
> If a synthesis parameter is ever added, it belongs in the cache key in the same
> change. [TODO.md](TODO.md) carries the durable fix, including the re-key migration that
> avoids paying for a rebuild at all.

---

## Audio

### Storage

Audio is a **derived artefact**, not stored in the CSV. Each spoken side is
cached by the hash of its voice key and text: `audio/<content-hash>.mp3` for the
banks, `audio-scripts/<content-hash>.mp3` for the new
ones `speak` and `script` make. A present
file is correct by construction, so a missing one is simply synthesised again,
and only text that changed is ever re-billed. `speak` and
`anki` each look in both, so a chunk is paid for once whichever comes first.

### What the voice says

`kallim speak` says a text exactly as it is written. A chunk also has notes for its
reader: its text is what you read, and the voice says its *spoken* form
(`spoken_text` in [src/kallim/model.py](src/kallim/model.py)). A bracketed note is
left unsaid when it is for the reader: a memory aid such as `(lit. every year
may you be well)`, a note holding Arabic, or grammar labels such as `(n.)` or
`(adj.)`. A note that changes which Arabic is right is said, because the prompt
needs it: `(female)`, `(f.)`, `(reply)`, `(two)`. A mixed note keeps only its
cues. Anki cards always show the full text, and `compose` writes the spoken form.

The cache key hashes the spoken form, so editing an unsaid note re-bills
nothing, and a line with no notes keys exactly as it would without this rule.

### Audio processing

- Normalise to −20 dBFS (loudness equalisation).
- Silence between clips is plain `AudioSegment.silent()`; its length depends on
  the render target below.

### Error handling

- **No retry.** Any API failure other than a refusal stops the run
  ([src/kallim/audio.py](src/kallim/audio.py)).
- **Anki skips a content-policy refusal** and logs the clip as blocked, so one refused
  chunk never sinks a whole deck. The log is `generate.log` in the run directory.
- **`speak` and `script` stop on a refusal instead**, because a track with a line
  missing is no longer its text. Neither writes a log file.

---

## Render targets

### 1. Spoken texts (`kallim speak`)

A text read aloud, line by line, in the voices and with the silences the text gives it
([what a text sounds like](README.md#what-a-text-sounds-like)).

- **The text decides everything.** No option changes what is heard. `speak` doesn't know
  whether a text is an article, a dialogue or something to practise with, so a new use
  is a new text and needs no new code.
- **It doesn't judge the text.** Whether the Arabic is right, and written so that a
  voice reads it properly, is settled before it gets here. It refuses only what it
  can't say: an empty text, a label it can't place, a line too long for one request, a
  voice that isn't set, or a cost the credits won't cover, if the balance can be read.
  All of that is checked before anything is spent. A refused line or a failed call can
  still stop it part-way; the clips already made are kept.
- **`kallim compose` writes chunks out as a text**: a topic, or what is being learned
  in Anki. English, time to say it, Arabic, time to say it again.

### 2. Anki cards with audio (`kallim anki`)

Active recall and testing. Also i+0 by design.

- **Two cards per chunk:** English → Arabic and Arabic → English, each side with
  its audio.
- **Incremental by construction.** The deck is a genanki `.apkg` imported by
  hand; each note's GUID comes from the chunk's `id`, so re-importing updates
  existing cards and keeps their scheduling. Nothing is ever deleted
  automatically.
- Anki keeps scheduling state; the CSV keeps content.

### 3. Lesson conversations (`kallim script`)

A clean [lesson transcript](#4-lesson-transcripts-clean-transcript), voiced: Arabic at conversation length, to listen to and
speak along with rather than drill.

- Input: a transcript in the layout of
  [the transcript rubric](rubrics/transcript.md#5-the-layout). The parser is
  strict, because a layout slip would drop a sentence or put it in the wrong voice.
- Two voices in one dialect, so the voice is selected by `Speaker`, not
  `Register`. That is the reason the synthesiser depends on the `Speech` port
  rather than on `Utterance`.
- Arabic only. The English is there to read and is never voiced, so a
  conversation's credit cost is its Arabic character count. A sentence the same
  person repeats is paid for once.
- Fixed gaps between sentences and longer ones at a section break (values under
  [Speech rate](#speech-rate)); no pause to speak in.
- Cached in `audio-scripts/`, deliberately apart from `audio/`: `prune` deletes
  anything in `audio/` that no chunk produces, which would be every sentence.
- Output: `<transcript's name>-conversation.mp3`, beside the transcript.

### 4. Lesson transcripts (`clean-transcript`)

A recorded lesson as one flowing conversation in Arabic and English, to read and
listen to, written to [the transcript rubric](rubrics/transcript.md). The raw
transcript stays beside it as the record.

### 5. Podcast-style CI (future)

Passive listening — comprehensible input with scaffolding. The bank is a
to-learn pile, so the podcast generates *around* the chunks with settled
connective material, not just restitching them.

---

## Pipeline

```mermaid
flowchart TB
  src["Recordings, notes, reading material"]
  src --> bank["chunks.csv"]
  src --> clean["Lesson transcript (clean-transcript)"]
  src --> bank2["Vocab from corrections (distil-lesson)"]
  src --> text["Any text"]
  bank -->|compose| text
  bank --> anki["Anki cards"]
  text -->|speak| mp3["Spoken text"]
  clean --> conv["Lesson conversation"]
  bank2 --> bank
```

A lesson's clean transcript and the chunks from its repair points are each made
from the raw transcript. Deriving the chunks from the clean one instead would lose
every correction the cleaning smoothed away, which is the material worth keeping.
The conversation is the clean transcript, voiced.

### The daily lesson task

[DEPLOYMENT.md](DEPLOYMENT.md) says how to set the task up. These are the choices
behind it:

- **ElevenLabs transcribes, not Google Meet.** Meet's own transcript of an Arabic
  meeting came back empty both times it was tried, once with only Modern Standard
  Arabic spoken.
- **It runs in the cloud, not as a Google script.** A Google script can send 50 MB at
  most, and a 50-minute lesson is about 740 MB of video.
- **Commands carry the files, not Claude's connectors.** The ElevenLabs connector
  needs a file picked by hand, a video that size can't go through the Drive one, and
  neither makes an MP3. The Drive one would also open the whole account, where the
  task's own login opens only the lessons.
- **A connector comes first for anything new.** Write a command only for a step that
  no connector can do.

---

## Commands and configuration

Every `kallim` command, with its flags, is in
[README → Commands](README.md#commands), and the `.env` variables are in
[README → Configuration](README.md#configuration). Dependencies are in
`pyproject.toml`; the one system dependency is `ffmpeg`, which
pydub needs for MP3 encoding and `extract_audio.py` calls directly.

---

## Project structure

```
kallim/
├── pyproject.toml       # package config, dependencies, console script
├── README.md            # how to use it
├── DESIGN.md            # this file
├── CLAUDE.md            # project instructions for Claude Code
├── TODO.md              # open work and the backlog
├── DEPLOYMENT.md        # how the daily lesson task is set up
├── chunks.csv           # the live MSA bank
├── egyptian.csv         # the frozen Egyptian bank
├── .env.example         # template for the gitignored .env
├── src/
│   └── kallim/          # all Python modules
│       ├── cli.py           # the `kallim` entrypoint
│       ├── model.py         # domain types: Utterance, Chunk, Speaker, Speech, TOPICS
│       ├── chunks.py        # the chunks.csv loader and the Chunks collection
│       ├── config.py        # paths and constants
│       ├── cache.py         # content-addressed audio cache + mp3 codec
│       ├── anki_progress.py # which bank chunks are being learned in Anki
│       ├── audio.py         # ElevenLabs adapters and quota
│       ├── transcript.py    # a text to read aloud: its lines, voices and silences
│       ├── speak.py         # any text -> MP3
│       ├── compose.py       # chunks -> a text to speak
│       ├── generate_anki.py # Anki deck
│       ├── script.py        # clean transcript -> two-voice conversation MP3
│       ├── transcribe.py    # lesson recording -> MP3 and raw transcript
│       ├── extract_audio.py # recording -> small MP3
│       ├── drive.py         # Google Drive as the place lessons are kept
│       ├── lesson.py        # a lesson's parts, fetched from storage and pushed back
│       ├── harvest.py       # vocab candidates -> appended, validated chunks
│       ├── lint.py          # bank validation
│       ├── plan.py          # dry-run cost reporting
│       ├── prune.py         # orphaned-audio deletion
│       ├── tags.py          # the topic registry, rendered
│       └── utils.py         # ids, hashing, Arabic normalisation, CSV io, run dirs
├── tests/               # pytest suite
├── rubrics/             # what a clean transcript and a good chunk look like
├── .claude/             # skills and the review agents that apply the rubrics
├── audio/               # cached bank clips (content-addressed; prune walks this)
├── audio-scripts/       # cached clips of any other text (prune never walks this)
├── transcripts/         # lesson transcripts (gitignored: private)
├── scratch/             # working files (gitignored)
└── output/              # one flat timestamped dir per run (gitignored)
```

---

## Scope discipline

Four outputs (lesson transcripts, spoken texts, lesson conversations and an
Anki deck) and one six-column bank. A new output, or a new column, needs a month of daily use
of these first; anything else is the avoidance trap. The product idea stays
parked until it works for Dave.
