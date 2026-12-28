---
name: extract-vocab
description: >-
  Mine authentic Arabic chunks from a **clean** lesson transcript (a local file
  or a Notion page), the Arabic Scratchpad or another text file into chunks.csv — via a Sonnet first-pass
  agent plus the deterministic `kallim harvest` command. Vocab only: it does not
  produce audio. For vocab from a lesson's corrections, use
  `distil-lesson` instead, which reads the raw transcript. For
  audio of a text, use `kallim speak`.
user-invocable: true
argument-hint: "<clean transcript path | recording title|date|url> | scratchpad | <file path>"
allowed-tools:
  - Read
  - Write
  - Task
  - Bash(uv run kallim *)
  - mcp__claude_ai_Notion__notion-fetch
  - mcp__claude_ai_Notion__notion-search
  - mcp__claude_ai_Notion__notion-query-data-sources
---

# Extract Vocabulary Skill

Mine **authentic** Arabic chunks from one named source into the Kallim
learning pipeline. Everything practiced must be real — a teacher's own
Arabic, a phrase she corrected, or an entry you captured yourself — never
synthetic. A Sonnet sub-agent does the first-pass extraction; the
deterministic `kallim harvest` command does the dedup, id assignment, and
validation.

## Input

`$ARGUMENTS` names **one** source:

- `scratchpad` — the Notion *Arabic — Scratchpad* page.
- a **clean** lesson transcript: a local file, or a Notion page by title, date or
  URL.
- a path to a local text file (transcript or notes).

If `$ARGUMENTS` is empty, ask the user which source to use.

## Steps

Follow these steps in order. Do NOT skip or reorder steps.

### 1. Resolve and fetch the source

- **`scratchpad`** → `notion-fetch` the Arabic Scratchpad
  (id in CLAUDE.local.md).
- **A recording** → `notion-fetch` the page directly if given a URL,
  otherwise `notion-query-data-sources` the Recordings data source
  (id in CLAUDE.local.md) to find it by
  title/date, then fetch it with `include_transcript: true`.

  **Fail-fast — clean transcripts only.** The extractor needs a clean
  transcript: **named** speaker labels (`المعلِّمة:` for the teacher, `ديفيد:`
  for David), with the English under each Arabic sentence. If
  the fetched body lacks that format — raw ASR, `SPEAKER S2/S3` labels, no
  labels, or a non-lesson recording (the Recordings DB also holds coaching
  and debugging sessions) — **stop** and tell the user to run
  [clean](../clean/SKILL.md) on its raw transcript file, then
  [translate](../translate/SKILL.md), first. Do not guess speakers from unlabelled text.
- **A file path** → `Read` it. A lesson transcript gets the check above and the
  *Clean transcript* rules in step 2. Any other file is taken as authoritative input.

### 2. First-pass extraction (Sonnet sub-agent)

Whatever the source, also read the **gap queue**: the section the Scratchpad's
capture rules name for gap captures, which holds things the learner reached for and
could not say, as English intent and a best attempt. Queue items are not
chunks and never go to the harvest; one stays in the queue until a candidate
resolves it. Pass the queue to the sub-agent so it can flag a candidate that
does.

First, fetch the current topic registry (see **Topic** below) so the sub-agent
files against the live registry, not a copy.

Dispatch a `Task` sub-agent with `model: sonnet`, passing the fetched source
text (and, for a lesson, its notes), that tag menu, the extraction rules below, and two sections copied
verbatim from where they are owned: **Rules for Arabic content** in
[DESIGN.md](../../../DESIGN.md#rules-for-arabic-content), and **4. Priority**
in the [chunk rubric](../../../rubrics/chunks.md#4-priority).
Copy them rather than paraphrase, so the sub-agent and the reviewer apply the
same words. Ask it to **write
`scratch/vocab_pairs.csv`** (columns
`arabic,english,register,topic,priority`, **no `id`**) and to **return
only a short count summary** — this keeps the long transcript out of the main
context.

The sub-agent's brief:

**What counts as a high-authority chunk**

- *Clean transcript:* the **teacher's** (`المعلِّمة`) lines. David's lines are
  rewritten, so take one only where the transcript shows her giving or accepting
  it. Skip anything its notes list as composed or changed, bare single words and
  trip-logistics chatter. The notes are in `<date>-notes.txt` beside it, or at the
  foot of an older one.
- *Scratchpad:* its entries are authentic by its own capture rules — take
  the `English⇥Arabic` tab-table pairs and the bullet chunk-lists; ignore
  the italic grammar-frame annotations `*(...)*` and correction notes.
- *Any other file:* the useful phrases and sentences a learner would memorise.

**Validity gate.** Keep a candidate only if it is teacher-origin/corrected
(or an entry from the Scratchpad or another file) **and** it passes the
sub-agent's own linguistic check — well-formed, correct meaning, sensible
tashkeel. Drop anything doubtful rather than pass it through.

**Fields, per candidate**

| Field | How to decide |
|-------|---------------|
| `arabic` | The Arabic text, clean of stray formatting; keep the transcript's tashkeel. **One surface form only** — never slash-alternates like عايز/عايزة (lint rejects them); emit each variant as its own row if both matter |
| `english` | Reuse the transcript's English if present, else translate |
| `register` | **Per phrase:** `egyptian` for Egyptian colloquial, `msa` for Fusha, `iraqi` for Iraqi — one lesson mixes registers, so decide line by line |
| `topic` | What it is about. Must be a topic `kallim tags` lists — an unregistered one is rejected. If the source is a genuinely new dossier, say so in the summary rather than coining a slug |
| `priority` | Per the rubric's Priority section passed in: `high` only for frames and discourse operators (see below); everything else `normal` (may be omitted — it defaults) | |

**Emit the frames, not just the sentences.** This is the highest-value thing the
extraction does, and the easiest to get wrong.

The bank runs heavy on content sentences and thin on the connective layer:
core operators such as `فِي الوَاقِعِ`, `بِصَرَاحَةٍ`, `عَلَى سَبِيلِ المِثَالِ` and
`مِنْ نَاحِيَةٍ أُخْرَى` are scarce. Extraction naturally selects for things that
look like sentences, and the highest-leverage material in any language does not
look like a sentence. It is in the lessons; take it.

So, alongside the sentences:

- **Discourse and stance operators** — `يَعْنِي`, `أَيْضًا`, `إِذَنْ`, `مَثَلًا`,
  `فِي الوَاقِعِ`, `بِالمُنَاسَبَةِ`, `بِالمُقَارَنَةِ مَعَ …`, `أَعْتَقِدُ أَنَّ …`. These
  manage the conversation itself and are topic-free. Take them even when they
  are a single word in the middle of a turn. `priority=high`.
- **Repair and metalinguistic phrases** — `كَيْفَ أَقُولُ …؟`, `مَا مَعْنَى …؟`,
  `لَمْ أَفْهَمْ، أَعِدْ مِنْ فَضْلِكَ`. Maximal use in a lesson, and the bank has
  almost none. `priority=high`.
- **Reusable frames trapped inside a sentence.** When a sentence is built on a
  generally applicable frame, emit the bare frame as its own row *in addition*
  to the sentence: Arabic + `...`, gloss + `...`, `priority=high`. The full
  sentence stays `normal`. Example in the bank: `كان لديَّ اهتمامٌ بـ...` —
  "I have been interested in...". Emit a frame once even if several sentences
  share it; dedup guards a re-run.

**What `high` means** is the rubric's Priority section, passed in verbatim. It
is a fact about the chunk, never learning state: whether David knows it yet
lives as a flag in Anki and never enters the CSV.

**Topic.** One registered slug. Fetch the registry live so this skill can never
drift from the code; a copied table goes stale the moment a topic is added:

```bash
uv run kallim tags
```

Source of truth: `TOPICS` in [model.py](../../../src/kallim/model.py); harvest rejects anything else,
so if the source really is a new dossier, report it rather than inventing a
slug — it needs a line in `TOPICS` first. Which topic is under current study is
a syllabus question, not a property of the registry, so the listing does not
mark one.

**Numbers in words, and dialect kept as dialect,** per the shared rules passed
in. Every Arabic field ends up as speech.

### 3. Harvest — dedup, id, validate, append, lint

One command does the whole deterministic tail:

```bash
uv run kallim harvest scratch/vocab_pairs.csv
```

It dedups each candidate against `chunks.csv` (diacritics-insensitive, so
vocalized and bare spellings of one phrase collapse to one), assigns an id,
validates the register, topic and priority, appends the survivors, and lints
the result. It never calls an external API or invents text.

**The rows land in `chunks.csv` uncommitted.** There is no staging file: the
working tree is the review surface, because git already separates what has
changed from what is committed and shows it in context. Re-running over the
same candidates adds nothing, so the command is safe to repeat.

If the bank fails to lint afterwards, the command says so and names the undo —
`git checkout chunks.csv` discards the batch whole.

### 4. Review what landed

Dispatch `/review-chunks --new`, which slices the rows added since `HEAD` and
puts the `chunk-review` agent over them.

This is the cheapest moment to catch a wrong topic, an unearned `priority`, a
gloss that drifts from the Arabic, or a frame left trapped inside a sentence:
nothing is committed, so a fix is an edit and a rejection is `git checkout`.

Fold its proposals into the summary rather than reporting them separately — the
user is deciding about one batch, not reading two reports.

### 5. Hand back

Report, in one summary:

- New chunks appended, and duplicates skipped (both from the harvest output)
- By register and by topic
- **The review agent's proposals**, with reasons — and in particular any frame
  it says is still trapped inside a sentence, since those are new rows rather
  than edits to existing ones
- `git diff --stat chunks.csv`
- **Gap captures resolved**: each candidate that answers a line in the gap
  queue, so the line can be cleared

**Then stop.** Do not commit. The user reads the diff and decides; they may edit
rows directly, and `git checkout chunks.csv` throws the batch away.

## Error handling

- **Notion fetch fails / page not found** → tell the user and stop.
- **Recording isn't a clean transcript** → fail-fast per step 1; point the
  user at [clean](../clean/SKILL.md), then [translate](../translate/SKILL.md).
- **Input file doesn't exist** → tell the user and stop.
- **`chunks.csv` doesn't exist** → harvest stops and names it (nothing to
  compare against).
