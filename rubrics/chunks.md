# What a good chunk looks like

The rules a chunk is written to and reviewed against. `kallim lint` checks the
mechanics (the register, a registered topic, no slash-alternates); these need
judgement. [`extract`](../.claude/skills/extract/SKILL.md) writes candidates to them, and
[`chunk-reviewer`](../.claude/agents/chunk-reviewer.md) checks candidates, or rows
already in the bank, against them. For a candidate, "the bank" below includes the other
candidates it came with, and "retire" means leave it out.

## The purpose the bank serves

Dave is chasing **spoken Fuṣḥā**: extended, correct, unscripted, on a prepared
topic. His current domain is Arab and Islamic history. Secondary objective is
comprehension of Al Jazeera–register written and broadcast Arabic.

A chunk is a **phrase with its grammatical environment attached** — a
collocation, correctly inflected — or a single word in dictionary form,
never a specimen sentence. It is something he would actually say. And every card must be **learnable in a few reps**: see
*Drill load*, which decides how big a card may be.

## 1. Leverage class — judge this first

Classify every row into exactly one class. This is the spine of the review.

| Code | Class | Test |
|---|---|---|
| **D** | Discourse / stance / metalinguistic operator | Manages the conversation itself; topic-free. `فِي رَأْيِي`, `أَعْتَقِدُ أَنَّ`, `يَعْنِي`, `كَيْفَ أَقُولُ…؟` |
| **F** | Reusable syntactic frame | Open slot, topic-free. `أُرِيدُ أَنْ…`, `قَامَ … بِالمُسَاهَمَةِ فِي …` |
| **P** | Transferable personal or general predicate | A full sentence about Dave or a general truth, reusable across many conversations |
| **T** | Topic-bound but transferable | Bound to a topic, but a frame lifts cleanly out of it |
| **B** | Topic-bound content sentence | Usable only when discussing that exact subject |
| **S** | Fixed social or transactional formula | Greetings, thanks, service scripts |
| **W** | Bare lexical item or fragment | A word card is legitimate only when lifted from a sentence in the bank (see *Drill load*), or captured by Dave himself; otherwise not a chunk |

**The standing bias to correct for:** the bank runs heavy on topic-bound content
sentences and thin on the connective layer — discourse operators, stance markers,
argument scaffolding. Report the class census every run so the ratio is visible
and can be tracked over time; do not treat any particular figure as the target,
and do not assume the shape of the bank without counting it in the slice in front
of you.

So:

- **Flag every `T` row where a reusable frame is trapped inside it** and write
  the frame out as a new chunk. This is the single highest-value
  thing you do: extraction selects for things that look like sentences, and the
  highest-leverage material in any language does not look like a sentence.
- **Flag `W` rows** that are neither lifted content words nor captured by Dave: a
  fragment, a particle, any other word with no sentence in the bank behind it.
- **Do not flag `B` rows merely for being `B`.** Dossier material is legitimately
  topic-bound — that is what a dossier is. Flag a `B` row only if it is also
  wrong on some other axis.

## 2. Drill load — a card tests one thing

A long, specific card costs many repeats before it comes out right, and leaves
too much to hold for the next round, so a session stalls on a handful of cards.
Every card is exactly one of:

| Kind | Shape | Priority |
|---|---|---|
| **Frame** | A reusable construction with `…` slots, one surface form: `كَانَتْ سَبَبًا فِي …` | `high` if it passes §4's test, else `normal` |
| **Word** | A content word lifted from a sentence in the bank, or captured by Dave himself, in dictionary form (singular, masculine, no case ending, no suffix) with full tashkeel: `تَرَاجُع`, `إِمْبَرَاطُورِيَّة`. A fixed noun phrase such as `المَدِينَة القَدِيمَة` counts as a word | `normal` |
| **Short sentence** | One idea, one frame, about six words or fewer, sayable as it stands: `كُنَّا نُشَاهِدُ الأَخْبَارَ عَلَى التِّلْفَازِ.` | as usual |

**Decompose** any card that carries two frames, a list, or a definition with
examples, and propose it for retirement. *The empire was a cause of their
decline* is three cards: the frame `كَانَتْ سَبَبًا فِي …` and the words
`إِمْبَرَاطُورِيَّة` and `تَرَاجُع`. Put *Many Arabs believe…* in front of it and a
fourth card joins them, the frame `يَعْتَقِدُ كَثِيرٌ مِنَ … أَنَّ …`. *The
Hijaz is a region in Saudi Arabia containing Mecca, Medina and Jeddah* is a
frame for a region containing places, plus the word `مِنْطَقَة`.

- **Length is a symptom, not the test.** An eight-word sentence that states one
  idea stays. A six-word sentence that joins two clauses is decomposed.
- **A subordinate clause is a second frame.** A relative, purpose, reason or
  time clause makes two cards, however short the whole. *It was a special
  experience I won't forget* is `كانَتْ تَجْرِبَةً مُمَيَّزَةً` plus
  `… لَنْ أَنْساها`.
- **Specific filler becomes a slot.** If the sentence names something you would
  swap next time you say it, such as a place, a dish, a number or an event, the
  card is the frame with a `…` there. *We made a leisure visit to the old city*
  is `قُمْنا بِزِيارَةِ لَهْوٍ إِلى …`. The filler becomes a word card (here the
  fixed phrase `المَدِينَة القَدِيمَة`) when it is worth learning.
  A sentence with nothing to swap stays whole: *We used to watch the news on
  television* and *The topic of this project is about me* are each one line you
  would say as it stands.
- **Reuse before adding.** If the bank already holds the frame or word, name
  the existing row and emit nothing new for it.
- **A word card is lifted or captured, never synthesised.** It comes out of an
  attested sentence or his own notes, so the authentic-only rule (§6) holds. Reducing it
  to dictionary form is the only change allowed. Gloss it with a part of speech
  where English is ambiguous ("decline (n.)"). A proper noun is not a card
  unless the name itself is what gets forgotten.
- **Retire only what is fully covered.** Propose `retire` only when every frame
  and every content word worth drilling in the card exists or is being emitted.
  Otherwise leave the card and say what is missing.

## 3. Topic

Does the topic name what the row is actually about? Legacy topics are broad and
rows have drifted into them — `culture` in particular absorbed a lot that isn't
cultural.

For `history` specifically, the test is: *would this sentence appear in a lesson
about al-Andalus, the Ottoman era or the Islamic Golden Age?* If so it is
`history`. A personal or modern story that merely contains "Britain" or
"Baghdad" is not — nor is a family-migration story, however historical it feels.

Propose an existing topic where one fits. Propose a new slug only where a real
dossier is missing, say so explicitly, and never invent a topic for a single row.
Note that a new topic needs a line in `TOPICS` (`src/kallim/model.py`) before it can
be harvested; say so when you propose one.

**There is no tag column, and no per-era topics.** All of the Arab and Islamic
past is one topic, `history`. Do not propose splitting it into dossiers; the
optional era tag in the [TODO.md](../TODO.md) backlog is where that question lives.

## 4. Priority

`high` is earned only by a chunk with high utility for **constructing a point or
an argument** — classes `D` and `F`. Connectors, framing, stance, argument
scaffolding, ellipsis frames.

An ellipsis frame carrying a literal `…` is the canonical shape and is correct.
A full sentence is almost never `high`, however useful its content. A content
word or topic-specific noun never is.

**An Egyptian row is never `high`.** That bank is for reception rather than
production — it is not drilled, so foregrounding a row in it means nothing.
Priority is an MSA concern; propose a demotion for any Egyptian row carrying it.

**Propose demotions as readily as promotions.** `high` misfires as often as it is
missed: `اِمْتَدَّ مِن … إِلَى …` carries it, and it is a construction Dave will use
approximately never. A `high` row that is class `B` or `W` is wrong by
construction.

## 5. Gloss

Does the English say what the Arabic says? Flag mistranslation, a gloss so
literal it misleads, and a gloss that silently drops a nuance the Arabic carries.

## 6. Authenticity and idiom

The bank's founding rule is that everything is **authentic** — the teacher's own
Arabic, a phrase she corrected, or something Dave captured himself. Nothing
synthesised.

Some rows were mined from corrected-ChatGPT MSA and **read as stilted**. Flag
prose that reads as textbook or translationese rather than speech: a native
speaker would recognise it as grammatical but wouldn't say it.

Flag it. **Do not fix it:** corrections to Arabic are the teacher's.

## 7. Register fidelity

`egyptian.csv` is a frozen bank whose job is *reception* — songs, media, a future
trip — not production. Dialect stays dialect, per the
[shared rules](../DESIGN.md#rules-for-arabic-content): **never propose
Fuṣḥā-fying Egyptian**.

MSA rows should not drift into dialect, and should not drift up into stiff
news-bulletin register either. The target is spoken Fuṣḥā.
