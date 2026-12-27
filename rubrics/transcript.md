# What a clean transcript looks like

A clean transcript is the lesson as one flowing conversation, in Arabic that can
be read and shadowed. The raw transcript beside it stays as the record of what
was actually said, so this one doesn't have to be.

[`clean-transcript`](../.claude/skills/clean-transcript/SKILL.md) writes to these
rules, and [`transcript-review`](../.claude/agents/transcript-review.md) checks
the result against them and the raw transcript. The rules for all Arabic in
kallim are in [DESIGN.md](../DESIGN.md#rules-for-arabic-content) and hold here
too.

## 1. It flows

- Each turn follows from the one before. Someone who has never heard the raw
  recording can follow it from start to finish.
- Every line is something a person would say aloud. One of the learner's that is
  correct but stilted is reworded. One of the teacher's is cut if nothing is
  lost with it, and otherwise keeps her wording.
- What goes: filler, false starts, repeats, echoes (`نعم`, a word said back),
  waiting, screen-sharing and scheduling. A gap they leave is closed. A `نعم` said
  while the other person is still working out a question is listening, not an
  answer to it.
- A repair is silent: the learner's line is already right, since it will be
  shadowed, and the raw transcript keeps the mistake. The teacher's
  restatement is cut too.
- An explanation stays as a short exchange, and so does a question choosing
  between forms or words. A request for a word the learner didn't have goes, as
  section 2 says.
- Everything the lesson was about is there, in order. A long lesson is not cut
  short towards the end.

## 2. It is true to the lesson

- Every idea comes from the raw transcript. Rewording is expected, and adding a
  fact, an opinion or a detail is not.
- The learner's turns become the Arabic the learner was reaching for, including
  what was said in English for want of the word. When the learner asked for a
  word, the question goes and the word is used in the learner's next sentence.
- Each idea stays with the speaker who said it, even when turns are merged.
- The teacher's turns stay close to what she said, put into correct Fuṣḥā only
  where she slipped. What she explains in English, apart from a word's meaning
  (section 3), is put into Arabic, and noted.
- What can't be recovered, or what the lesson left unsettled, is left out and
  listed in the notes. It is never guessed.
- One lesson can swap the raw labels part-way through. Feminine address forms
  directed at the teacher (`تفهمينني`) confirm which voice is hers.

## 3. It can be shadowed

- One sentence to a line, short enough to say in a breath. A longer one is split
  where a speaker would pause.
- Full tashkīl on every word of Fuṣḥā, right for the word's place in the
  sentence, case endings included. Dialect carries its spoken vowels.
- No English in the Arabic. When the teacher explains a word's meaning in
  English, at whatever length, the Arabic line is the word alone and her
  explanation is its English, on one line. An Arabic definition is never written for her. An
  English word inside her Arabic sentence is replaced by the Arabic one, and
  noted.

## 4. The English

- It says what the Arabic says, in natural English: nothing added, no nuance
  dropped, and not so literal that it misleads. Where the Arabic turns on
  something English doesn't mark, such as gender, the English may name it.
- Under a word whose meaning the teacher explained in English, it is her
  explanation (section 3).

## 5. The layout

Plain text, with no Markdown. The labels and field names are copied exactly as
they are here, without further tashkīl:

```
<Arabic title>
<English title>

التاريخ: YYYY-MM-DD


<Arabic section heading>
<English section heading>

المعلِّمة: <one Arabic sentence>
<its English>

<the next sentence of the same turn>
<its English>

ديفيد: <one Arabic sentence>
<its English>


ملاحظات
Notes

<one note to a line, in English>
```

- The label is on the first sentence of a turn only. A turn that runs past a
  heading is labelled again under it.
- The English goes under each sentence, with a blank line after it. Two blank
  lines come before a section.
- Every sentence, a single word included, ends in one of `. ؟ ! ، ؛ : …`, with
  nothing after it but a closing `»`. A title or heading ends in none of
  them. There are no brackets in the Arabic.
- The date comes from the raw file's name. If the name has none, leave the line
  out.
- The notes list what was left out as unclear or unsettled, any turn that is
  more composed than repaired, any slip of the teacher's that was changed and any
  English of hers that was replaced or put into Arabic.
