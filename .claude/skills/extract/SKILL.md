---
name: extract
description: >-
  Find Arabic worth learning in a lesson, a voice note, David's vocab Google Doc or
  any other Arabic text, have it reviewed, and show David the candidates. Adds the
  ones he accepts to the chunk library, never before he has answered. Doesn't check
  chunks already in the library: ask for the `chunk-reviewer` agent.
user-invocable: true
argument-hint: "<text | lesson folder | link to the Doc>"
allowed-tools:
  - Read
  - Write
  - Edit
  - Task
  - Bash(mkdir -p scratch/*)
  - Bash(uv run kallim tags)
  - Bash(uv run kallim harvest *)
---

# Extract

Turns a text into **candidates**: a CSV of new chunks for David to accept or turn down.
It doesn't clean the text ([clean](../clean/SKILL.md) does) or make cards from the chunks
(`kallim anki` does).

## Steps

### 1. Read the source

`$ARGUMENTS` says what it is. If it is empty, ask.

Everything you make goes in one folder, `scratch/extract-<name>/` in the repo. `<name>`
is the lesson's date, or the text's own name. Never put the source itself in it: the folder
goes in the bin at the end. If it is there already, look at its `list.md`:

- **It is for another source:** add a word to `<name>`.
- **It has David's answers on it:** go to step 6.
- **It has no answers yet:** show him the list, ask as step 5 says, and go on to step 6.
- **There isn't one:** an earlier run stopped partway. Start again and write over it.

The source is one of these:

- **A lesson's folder, or one of its transcripts.** It has a raw transcript
  (`<date>-raw.txt`, or `raw transcript.txt` in the shared drive), a clean one
  (`<date>.txt` or `transcript.txt`) and notes (`<date>-notes.txt` or `NOTES.txt`). Read
  all there are. If a transcript is missing, work from the one you have and say so in
  step 5.
- **A voice note.** Write it out with `uv run kallim transcribe`, which costs ElevenLabs
  credits, unless that has been done.
- **David's vocab Google Doc.** Read it with the Drive tools for the account it is in.
- **Any other text.**

The reviewer can only read files on this computer, so save a copy of anything you read
with the Drive tools into the folder.

Read all of it, in parts if it is long. Then read
[rubrics/chunks.md](../../../rubrics/chunks.md) and
[DESIGN.md's Arabic rules](../../../DESIGN.md#rules-for-arabic-content), the only copy of
what makes a good chunk, and run `uv run kallim tags` for the topics.

### 2. Find what is worth learning

**In a lesson**, start with the raw transcript. It shows where David got stuck, which
cleaning smooths away. The most useful are at the top:

| What happened | What to take |
|---|---|
| He said something and the teacher put it another way | Her version |
| He asked how to say something and she showed him | Her answer |
| He said something and she agreed it was right | His version |

Settle who is who from what is said, because the raw labels can be swapped. The raw
spelling is rough and unvowelled, so take the spelling and vowels from the same place in
the clean transcript. Her words are often in one of David's lines there. If the clean one
has different words, take what she said and vowel it yourself.

Then take the teacher's useful lines from the clean transcript. Take one of David's only
where the raw transcript shows her giving or accepting it, because his lines there are
rewritten. Check any line the notes list as composed or changed against the raw
transcript, and take only the words she said.

**In anything else**, take the phrases David would want to say. In his own Doc or voice
note, that is everything he put there. Add the vowels if it has none.
Leave out an entry with no Arabic, only what he wanted to say in English, and list it in
step 5: never make up the Arabic for him.

**Everywhere**, take the short phrases that hold talk together as well as the
sentences: `فِي الوَاقِعِ`, `بِالنِّسْبَةِ لِي`, `مَا مَعْنَى …؟`, `يَعْنِي`. They are easy to
pass over, a single word in the middle of a turn. Leave out arrangements about the
lesson itself, and anything you aren't sure is correct Arabic, and keep a list of what you
weren't sure of.

### 3. Write the candidates

Write `scratch/extract-<name>/candidates.csv`.

The first line is this header, and each line after it is one chunk, written to the rubric.
Put quotes round a field with a comma in it.

```
arabic,english,register,topic,priority
```

- **Arabic** for a word card is in dictionary form, even if the word came up as a
  conjugated verb.
- **English** is never blank. Use the text's own where it has some.
- **Register** is `msa`, `egyptian` or `iraqi`, decided phrase by phrase.
- **Topic** is one `kallim tags` lists. If none fits, use the nearest and say so in
  step 5.

Then check it:

```bash
uv run kallim harvest scratch/extract-<name>/candidates.csv
```

It adds nothing. Put right any row it refuses. For each duplicate, it names what it
matched. Take out one the library has, and all but one of a phrase the file repeats. It
ignores vowels, so a match can be a different word: take that out too, because it can't be
added, and tell David in step 5. If no candidates are left, tell David that and what you
left out, then finish as step 6 does after adding.

### 4. Review

Dispatch the [`chunk-reviewer`](../../agents/chunk-reviewer.md) agent with the path of the
candidates and those of the source, and say whether the source is a lesson, David's own
notes or something else. Give it up to 120 rows at a time. Add the new chunks it proposes
to the file and run step 3's check again. Apply none of its other proposals: the choice is
David's.

### 5. Show David, and wait

Write `scratch/extract-<name>/list.md` and show it to David. It starts with where the source
is, then has every candidate, numbered, with:

- its Arabic and English, and its topic and priority
- where it came from: for a correction, what David said and what the teacher said
- the reviewer's advice, if it had any, with its reason, even where that is to leave it out

Mark the chunks the reviewer added as its own. Mark any word from a voice note that you
aren't sure of: a new word is the one most likely to have been mispronounced or misheard.
Then list what you left out, because you weren't sure of it or it had no Arabic, and give
the reviewer's count of each class.

Ask which to add, and stop. Say that each goes in as listed unless David also takes the
reviewer's change. If nobody is there to answer, leave the folder where it is and finish.

### 6. Add what David accepts

Write his answers at the top of `list.md`, so that they aren't asked for twice. Change the
candidates file to what was accepted, then:

```bash
uv run kallim harvest scratch/extract-<name>/candidates.csv --add
```

If it fails, show David what it says and stop there, keeping the folder. Once that is put
right, run it again: it skips anything already added.

Otherwise report what was added. The rows are uncommitted, and stay so. Then finish:

- **Clear David's own notes**, so that what he turned down isn't offered again. An entry is
  settled once he has accepted it or turned it down, or if the library already had that
  very word. One you left out is not settled, nor is a different word that only matched
  without vowels. In the Google Doc, delete the settled entries and leave the rest. Put a
  voice note in the bin (Drive's, or `gio trash` for a file here) once everything in it is
  settled. Otherwise keep it, and ask David. If you can't do either, ask him to.
- **Leave any other source where it is.** A lesson is kept. A podcast or an article goes
  in the bin only when David says he has finished with it.
- **Put the folder in the bin**: `gio trash scratch/extract-<name>`.

## Guardrails

- **Never add to the library before David answers.**
- **Never commit**, neither the chunks nor a transcript: lessons are private and this
  repo is public.
