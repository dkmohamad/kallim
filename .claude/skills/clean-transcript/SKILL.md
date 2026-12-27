---
name: clean-transcript
description: >-
  Turn a raw ASR lesson transcript, a local file from `kallim transcribe`, into
  a clean one: the lesson as a flowing, vocalised, bilingual conversation to
  read and shadow. This is what `extract-vocab` requires as input. It produces no
  audio; for a lesson conversation to listen to, and vocab from the repair
  points, use `distil-lesson`, which reads the raw transcript instead. For audio
  to shadow, use `shadow`.
user-invocable: true
argument-hint: "<path to the raw transcript>"
allowed-tools:
  - Read
  - Write
  - Edit
  - Task
---

# Clean Transcript Skill

A raw transcript is machine ASR: unvowelled, thinly punctuated, speakers
labelled `SPEAKER S1` / `SPEAKER S2` and no English. Unreadable as a study
artefact. This turns one into a conversation worth reading and shadowing, and
[extract-vocab](../extract-vocab/SKILL.md) takes a lesson only in this form.

Which skill fits which job is in the README's
[What do you want to do?](../../../README.md#what-do-you-want-to-do) table.

Cleaning turns a learner's broken attempts into good sentences, which is right
for shadowing and wrong for harvesting: the broken attempt is the signal
`distil-lesson` exists to catch. So the raw file is never edited.

## Steps

### 1. Read the raw transcript

`$ARGUMENTS` is its path. Read **all** of it, in parts if it is long, before
writing anything. If it isn't an Arabic lesson, write no transcript and
say why. If it came from `uv run kallim lesson prepare`, put the reason in a file
and set the lesson aside with the `lesson stop` command `prepare` printed.

### 2. Establish who is speaking

Read [rubrics/transcript.md](../../../rubrics/transcript.md) and
[DESIGN.md's Arabic rules](../../../DESIGN.md#rules-for-arabic-content) first.
Together they are the only copy of the rules, and their speaker rules govern this
step.

Settle who is who, `SPEAKER S?` included, before assigning a label: a swap gets
the learner's attempts mined as the teacher's Arabic.

### 3. Write the clean transcript

Write it to the rubric's rules and layout, beside the raw file and under the same
name without `-raw`: `<date>-raw.txt` becomes `<date>.txt`. If its name has no
`-raw`, add `-clean` instead. For a long lesson, `Write` the header and first
section, then add each later section with `Edit`, so that none of it is
cut short to fit.

### 4. Review

1. Dispatch the [`transcript-review`](../../agents/transcript-review.md) agent
   with both paths. It judges the text without having written it. If it answers
   `Clean`, go to step 5.
2. Fix every fault the raw transcript supports. Where it doesn't support one,
   leave the line and say why in step 5.
3. Dispatch it once more, with both paths and the faults you fixed. Fix what it
   reports the same way, and don't dispatch a third time. Where the raw still
   doesn't settle what was said, leave it out and add it to the notes.

### 5. Report

- The section count and how many turns each speaker has
- **Whether the speaker labels were swapped**, and how you determined it
- What the notes list, and what the review found

## Guardrails

- **Never commit a transcript.** `transcripts/` is gitignored because lessons are
  private and this repo is public.
