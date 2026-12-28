---
name: translate
description: >-
  Put natural English under each line of an Arabic text that has none, changing
  nothing else. Use after `clean`, or on any Arabic that is already correct, to read
  it with its meaning or hear both languages with `kallim speak`. A lesson needs it
  before `kallim push` will save it. Doesn't correct the Arabic: `clean` does.
user-invocable: true
argument-hint: "<path to the Arabic text>"
allowed-tools:
  - Read
  - Write
  - Edit
  - Task
  - Bash(mkdir -p scratch)
  - Bash(cp *)
  - Bash(diff *)
---

# Translate

Adds the English to an Arabic text, in the same file. English that is already there
stays: in a lesson it can be the teacher's own explanation of a word, which nothing
else records.

## Steps

### 1. Keep a copy and read

`$ARGUMENTS` is the text's path. Copy it to `scratch/<name>-before.txt` in the repo,
making `scratch/` if it isn't there, so that the text can be compared with it. Never put the
copy in a lesson's folder, because `push` refuses a file it doesn't know.

Read all of the text, and
[the English and layout sections of the rubric](../../../rubrics/transcript.md#4-the-english).

### 2. Add the English

Put English to the rubric beneath each Arabic line that has none, headings included: the
words alone, with no `>` or other mark in front of them. Touch nothing else: not the Arabic, the
English already there or the blank lines. If a line of Arabic looks wrong, translate it
as it is written and report it.

### 3. Check that nothing else changed

```bash
diff scratch/<name>-before.txt <the text>
```

`diff` puts its own `>` before a line that was added and `<` before one that was changed
or lost; neither belongs in the text. Every change should be an English line added. Put
right anything lost or changed, and take out any blank line added. A last line that
differs only in `\ No newline at end of file` is fine.

### 4. Review

1. Dispatch the [`transcript-reviewer`](../../agents/transcript-reviewer.md) agent with
   the text's path, asking for the check after translating. If it answers `Clean`, go to
   step 5.
2. Fix what it finds in the English you wrote, and repeat step 3.
3. Dispatch it once more, with the same path and check, and the faults you fixed. Fix
   what it reports the same way, and don't dispatch a third time.

### 5. Report

How many lines you translated, any Arabic that looked wrong, and what the review found.
