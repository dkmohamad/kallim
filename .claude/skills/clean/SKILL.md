---
name: clean
description: >-
  Turn Arabic that isn't ready to read or hear (a raw lesson transcript from
  `kallim transcribe`, a podcast transcript, captions, an article) into correct,
  fully vowelled Arabic in lines short enough to say. Adds no English: `translate`
  does that. Not needed for text that is already correct. For vocab from a lesson's
  corrections, use `distil-lesson`, which reads the raw transcript.
user-invocable: true
argument-hint: "<path to the text>"
allowed-tools:
  - Read
  - Write
  - Edit
  - Task
---

# Clean

Makes one text file into another: the same content, in Arabic that can be read aloud
by `kallim speak` or translated by [translate](../translate/SKILL.md).

The source is never edited. In a lesson, the learner's broken attempts are what
`distil-lesson` looks for, and cleaning smooths them away.

## Steps

### 1. Read the source

`$ARGUMENTS` is its path. Read all of it, in parts if it is long, before writing
anything. If it has no Arabic to clean, write nothing and say why.

Then read [rubrics/transcript.md](../../../rubrics/transcript.md) and
[DESIGN.md's Arabic rules](../../../DESIGN.md#rules-for-arabic-content). Together they
are the only copy of the rules. The rubric says how much may change in a lesson, a
podcast and an article: settle which this is.

In a lesson, settle who is who, `SPEAKER S?` included, before giving anyone a label. The
raw labels can be swapped, or two people's turns run together under one, so go by what is
said. With a wrong label, the learner's attempts get mined as the teacher's Arabic. Leave
out and note a turn that could be either's.

### 2. Write the Arabic and its notes

Write it to the rubric, beside the source. `<date>-raw.txt` becomes `<date>.txt`, and
any other `<name>.txt` becomes `<name>-clean.txt`, unless you were given a path. Write a
long one a section at a time, so that none of it is cut short to fit.

Put the [notes the rubric asks for](../../../rubrics/transcript.md#6-the-notes) beside it,
one to a line, in a file named after it: `<date>.txt` has `<date>-notes.txt`. In a lesson,
write its topic first, in English. If the file is there already, keep every word of it and
add yours at the end, without a second topic. With nothing to note, write no file.

### 3. Review

1. Dispatch the [`transcript-reviewer`](../../agents/transcript-reviewer.md) agent with
   the paths of the source, the text and the notes, asking for the check after cleaning.
   It judges the text without having written it. If it answers `Clean`, go to step 4.
2. Fix every fault the source supports. Where the source shows the text was right, keep
   the line and say so in step 4. Where it doesn't settle what was said, leave that out.
   Correct the notes you wrote to match.
3. Dispatch it once more, with the same paths and check, and the faults you fixed. Fix
   what it reports the same way, and don't dispatch a third time.

### 4. Report

- how many sections and lines there are
- in a lesson, whether the raw labels were swapped or run together, and how you know
- what the review found

## Guardrails

- **Never commit a transcript.** Lessons are private and this repo is public.
