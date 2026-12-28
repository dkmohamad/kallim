# What a clean transcript looks like

A clean transcript is a text that can be read, said and heard: correct, fully vowelled
Arabic in short lines, with English beneath them once it is translated. The source
beside it stays as the record, so this one doesn't have to be.

[`clean`](../.claude/skills/clean/SKILL.md) writes the Arabic and
[`translate`](../.claude/skills/translate/SKILL.md) the English, and
[`transcript-reviewer`](../.claude/agents/transcript-reviewer.md) checks each against
these rules. The rules for all Arabic in kallim are in
[DESIGN.md](../DESIGN.md#rules-for-arabic-content) and hold here too.

## 1. It can be said

- One sentence to a line, short enough to say in a breath. A longer one is split where
  a speaker would pause, and each piece keeps the words its grammar needs.
- Full tashkīl on every word of Fuṣḥā, right for the word's place in the sentence, case
  endings included. Dialect carries its spoken vowels.
- No English in the Arabic. A name or a borrowed word is written in Arabic letters.
- Nothing is there that wouldn't be said aloud: no brackets, sources or page furniture.

## 2. It is true to the source

- Every idea comes from the source. Adding a fact, an opinion or a detail is never
  right, and everything the source was about is there, in order. A long one is not cut
  short towards the end.
- What can't be recovered, or what a lesson left unsettled, is left out and noted. It is
  never guessed.
- How far the wording may change depends on the source:

| Source | What may change |
|---|---|
| A lesson | Section 3 |
| A podcast, captions or a voice note | What was misheard, vowels and punctuation. Fillers and false starts go. The rest is as it was said |
| An article | The words stay the author's: long lines are split, and vowels and end punctuation added. Questions for a teacher, grammar notes, word-for-word glosses and anything that repeats an earlier line are left out |

In every one, numbers become words, and English that the source has under its Arabic
stays there.

## 3. A lesson

The lesson as one flowing conversation. Someone who has never heard the recording can
follow it from start to finish.

**What stays and goes**

- Every line is something a person would say aloud, and each turn follows from the one
  before.
- What goes: filler, false starts, repeats, echoes (`نعم`, a word said back), waiting,
  screen-sharing and scheduling. A gap they leave is closed. A `نعم` said while the
  other person is still working out a question is listening, not an answer to it.
- An explanation stays as a short exchange, and so does a question choosing between
  forms or words.

**The learner**

- The learner's turns become the Arabic the learner was reaching for, including what was
  said in English for want of the word. A line that is correct but stilted is reworded.
- A repair is silent: the learner's line is already right, since it will be practised,
  and the raw transcript keeps the mistake. The teacher's restatement is cut too.
- When the learner asked for a word, the question goes and the word is used in the
  learner's next sentence.

**The teacher**

- Her turns stay close to what she said, put into correct Fuṣḥā only where she slipped.
  One that is stilted is cut if nothing is lost with it, and otherwise keeps her wording.
- When she explains a word's meaning in English, at whatever length, the Arabic line is
  the word alone and her explanation is written beneath it, on one line. This is the one
  piece of English that cleaning writes. An Arabic definition is never written for her.
- Anything else she says in English is put into Arabic, and noted. So is an English word
  inside her Arabic sentence.

**Who said it**

- Each idea stays with the speaker who said it, even when turns are merged. The learner's
  own writing is the learner's, whoever reads it out.
- One lesson can swap the raw labels part-way through. Feminine address forms directed
  at the teacher (`تفهمينني`) confirm which voice is hers.

## 4. The English

- It says what the Arabic says, in natural English: nothing added, no nuance dropped,
  and not so literal that it misleads. Where the Arabic turns on something English
  doesn't mark, such as gender, the English may name it.
- It is close enough to the Arabic to prompt it: the same order where English can bear
  it, and one English line for each Arabic one, a split sentence included.
- It can be said too: no brackets, no word-by-word hyphens, and names as an English
  voice can say them (Jaafar, not Jaʿfar). It starts with an English letter, or a label
  `English:` if it can't.
- Under a word whose meaning the teacher explained in English, it is her explanation.

## 5. The layout

Plain text, with no Markdown, title or date. The labels are copied exactly as they are
here, without further tashkīl:

```
<Arabic section heading>
<English section heading>

المعلِّمة: <one Arabic sentence>
<its English>

<the next sentence of the same turn>
<its English>

ديفيد: <one Arabic sentence>
<its English>


<the next Arabic section heading>
<its English>
```

- The English goes straight beneath its Arabic, with no Markdown mark in front of it. In
  a lesson, no line has both languages on it, labels included. A text that hasn't been
  translated is the same without the English lines.
- One blank line comes between sentences, and two before a section. The first line of
  the file is the first heading, or the first sentence of a text without any.
- Every sentence, a single word included, ends in one of `. ؟ ! ، ؛ : …`, with nothing
  after it but a closing `»`. A heading ends in none of them.
- In a lesson, every section has a heading, and the label is on the first sentence of
  each turn only. A turn that runs past a heading is labelled again under it.
- Anything else has no speaker labels, because its speakers have no voices here. In
  dialect, the first Arabic sentence of the text, and of each section, starts with
  `Iraqi:` or `Egyptian:`, which sets the voice. An article keeps its own headings.

## 6. The notes

They are kept out of the text, because everything in the text is read aloud. They list,
in English:

- what was left out as unclear or unsettled
- any turn of a lesson that is more composed than repaired
- any slip of the teacher's that was changed, and any English of hers that was replaced
  or put into Arabic
