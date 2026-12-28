---
name: distil-lesson
description: >-
  Harvest vocab candidates from the corrections in one recorded Arabic lesson,
  into chunks.csv, uncommitted. Reads the **RAW** transcript, a local file or a
  page in the Notion Recordings database, never the clean one. For vocab from a
  clean transcript, the Scratchpad or a text file, use `extract-vocab` instead.
  For the lesson as a conversation, use `clean` and `translate` to read it, then
  `kallim speak` to hear it.
user-invocable: true
argument-hint: "<raw transcript path | recording title|date|url>"
allowed-tools:
  - Read
  - Write
  - Task
  - Bash(uv run kallim *)
  - Bash(git diff *)
  - mcp__claude_ai_Notion__notion-fetch
  - mcp__claude_ai_Notion__notion-query-data-sources
---

# Distil Lesson Skill

The most useful vocab in a lesson is where the learner got stuck and the teacher
helped. This finds those moments and harvests them.

The rules for all Arabic in kallim are in
[DESIGN.md](../../../DESIGN.md#rules-for-arabic-content) and hold here too.

## The rule that shapes everything

**Read the RAW transcript. Never the clean one.**

Cleaning merges a learner's broken attempts into coherent sentences — and the
broken attempt *is* the signal. Once `تَكَشَّفْتُ` has been tidied into
`اِكْتَشَفْتُ`, there is no longer a correction to detect, just two people
talking fluently. Clean-then-extract silently discards the highest-value
chunks in the lesson.

## Steps

Follow these in order. Do NOT skip or reorder.

### 1. Find the raw transcript

`$ARGUMENTS` is a file path, or names one lesson in the Recordings database by
title, date or Notion URL. If empty, ask. `Read` a file. For a recording, query
the data source (id in CLAUDE.local.md), then fetch the page with
`include_transcript: true`.

If the speakers are named (`المعلِّمة:`), it is a clean transcript. Stop, and use the
raw file it was made from.

The raw transcript is `SPEAKER S1:` / `SPEAKER S2:`, unvowelled, with ASR
errors. Verify who is who from the content, per the shared rules: the student
is the one being corrected. Do the same for `SPEAKER S?`, speech the transcriber
could not attribute.

Expect junk: ASR bleed from unrelated recordings, mangled proper nouns
(`جزار قباني` for `نزار قبّاني`), and stray English. Ignore it.

### 2. Harvest the repair points

Work through the raw and mark every moment the student was stuck.

| Signal | What happened | Value |
|---|---|---|
| correction | Student produced something; teacher reformulated it | Highest — a thing he meant to say and couldn't |
| elicitation | Student asked how to say something; teacher demonstrated | Highest — a gap he noticed himself |
| confirmation | Student produced something; teacher affirmed it | Medium |
| introduced | Teacher brought in new material unprompted | Lower |

**Signal is not a column.** There is no such field on `VocabEntry`, and a sixth
column makes the row fail to parse. Keep it in your head and group the report by
it in step 3.

Also take the **connective layer**, which is not a repair and is easy to miss:
discourse operators (`يَعْنِي`, `أَيْضًا`, `إِذَنْ`, `مَثَلًا`, `فِي الوَاقِعِ`),
stance markers (`أَعْتَقِدُ أَنَّ`, `بِالنِّسْبَةِ لِي`), and repair phrases
(`كَيْفَ أَقُولُ …؟`, `مَا مَعْنَى …؟`). Take them even when they are one word
mid-turn. The bank is starved of these and full of content sentences.

**The harvest rules live in [extract-vocab](../extract-vocab/SKILL.md)** (how to
emit a frame trapped inside a sentence, one surface form per row, register
fidelity) and the [chunk rubric](../../../rubrics/chunks.md#4-priority) (which
rows earn `priority=high`). Read them and apply them; do not restate them here, or the
copies drift and the bank gets whichever one ran.

#### Writing them

```bash
uv run kallim tags                               # the live topic registry
uv run kallim harvest scratch/vocab_pairs.csv    # dedup, id, validate, append, lint
```

Candidates go to `scratch/vocab_pairs.csv` in `VocabEntry.FIELDS` order
(`arabic,english,register,topic,priority`) — five columns, no more. An
unregistered topic is rejected, so read `kallim tags` before filing one.

The rows land in `chunks.csv` **uncommitted**, and that is the review surface.
Dispatch `/review-chunks --new` over them, then report `git diff --stat
chunks.csv`. Commit nothing.

### 3. Report

- **The repair points found**, by signal
- The rows added, and what `/review-chunks` said of them

## Guardrails

- **Never harvest from a clean transcript.** See the top of this file.
- **Never name the teacher** in any output (see
  [DESIGN.md](../../../DESIGN.md#rules-for-arabic-content); repeated here because
  this skill handles her words directly).
- **Never commit.** The harvest lands in `chunks.csv` uncommitted and stops
  there; the diff is Dave's to read.
