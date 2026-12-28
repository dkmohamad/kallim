"""Voice a clean lesson transcript as a two-voice Arabic MP3.

The transcript is the one ``clean-transcript`` writes, to the layout in
``rubrics/transcript.md``: sections of sentences, each with its English beneath.
The MP3 goes beside it, and the transcript is what you read while you listen.

Two things make it different from ``generate``, which renders the chunk banks:

- **Two voices in one dialect.** Both people speak MSA, so ``Register`` cannot
  tell them apart. A ``Speaker`` selects the voice instead, which is why the
  synthesiser depends on the ``Speech`` port rather than on ``Utterance``.
- **Arabic only.** The English is there to read and is never voiced, so it costs
  nothing.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from dotenv import load_dotenv

from .audio import ElevenLabsSynthesiser, Quota, get_quota, make_client, voice_map
from .cache import AudioCache, needs_synth
from .config import SCRIPT_AUDIO_DIR, TTS_MODEL_ID
from .model import PlayableAudio, Speaker, Synthesiser
from .utils import content_hash

if TYPE_CHECKING:
    from pydub import AudioSegment

__all__ = ["CONVERSATION_SUFFIX", "Line", "Script", "run"]

# What the MP3's file name ends with, after the transcript's own name.
CONVERSATION_SUFFIX = "-conversation.mp3"

# Between sentences. Long enough to hear the handover, short enough that the track
# still sounds like a conversation rather than a drill.
_GAP_MS = 700
_SECTION_GAP_MS = 1600

# The transcript's layout: two blank lines before a section, one before a sentence.
_SECTION_BREAK = re.compile(r"\n{3,}")
_SENTENCE_BREAK = "\n\n"
_DATE_FIELD = "التاريخ:"
_NOTES_HEADING = "ملاحظات"

# Every sentence ends in one of these, and no title or heading does. That is how a
# misplaced blank line is caught, before it turns one into the other.
_SENTENCE_END = re.compile(r"[.؟!،؛:…]»?$")

# Text before a colon is a speaker's label if any word has no vowels, or if it is a
# known label without them. Sentences are fully vowelled, so one with a colon isn't.
_LABEL = re.compile(r"(?P<label>[^:]+?)\s*:\s*(?P<text>.*)")
_VOWELS = re.compile(r"[ً-ْ]")

# The voice misreads digits, Latin letters mean the English is where the Arabic
# should be, and a bracket is a note to the reader.
_UNSPEAKABLE = re.compile(r"[A-Za-z0-9٠-٩()\[\]{}]")
_ENGLISH = re.compile(r"[A-Za-z]")
_DIRECTION_MARKS = "\u200e\u200f"


@dataclass(frozen=True, slots=True)
class Line:
    """One sentence, and who says it.

    Satisfies ``Speech``, so it goes through the same TTS adapter and the same
    content-addressed cache as a bank ``Utterance``. Its voice is the speaker,
    so the same sentence said by each of them caches as two clips rather than
    one of them silently serving the other's audio.
    """

    speaker: Speaker
    text: str

    @property
    def voice(self) -> str:
        """The voice-map key selecting who says it."""
        return self.speaker

    @property
    def spoken(self) -> str:
        """The sentence itself: nothing in one is left unsaid."""
        return self.text

    @property
    def key(self) -> str:
        """Content hash identifying this line's audio, from what is said."""
        return content_hash(f"{self.speaker}\n{self.spoken}")


@dataclass(frozen=True, slots=True)
class Script:
    """A clean transcript's title and its sentences, section by section, in order."""

    title: str
    sections: Sequence[Sequence[Line]]

    @classmethod
    def parse(cls, text: str) -> Script:
        """Read a clean transcript, leaving out its headings and notes.

        Strict on purpose: this is about to be paid for, and a sentence dropped or
        said in the wrong voice isn't noticed until someone listens to it.

        Raises:
            ValueError: If there are no sentences, a blank line is missing or extra,
                or a sentence has no English beneath it, no known speaker, or
                anything a voice would misread.
        """
        title, *sections = _SECTION_BREAK.split(text.strip())
        if not sections:
            raise ValueError("no sentences to voice")
        name = _title(title)
        spoken = [
            _lines(section)
            for section in sections
            if section.splitlines()[0].strip() != _NOTES_HEADING
        ]
        if not spoken:
            raise ValueError("no sentences to voice")
        return cls(name, spoken)

    @property
    def lines(self) -> list[Line]:
        """Every sentence, in order."""
        return [line for section in self.sections for line in section]

    def due(self, cache: AudioCache, *, force: bool) -> list[Line]:
        """The sentences to pay for, each once however often it is said."""
        due = {ln.key: ln for ln in self.lines if needs_synth(ln, cache, force=force)}
        return list(due.values())


def synthesise(
    lines: Sequence[Line], synth: Synthesiser, cache: AudioCache, *, force: bool
) -> dict[str, PlayableAudio]:
    """Make each clip that is missing, once, and return every clip by its key.

    A content-policy refusal is *not* swallowed here, unlike ``ensure_cached``:
    a script is one continuous track, so a missing clip would leave a silent
    hole mid-dialogue rather than one skipped flashcard.
    """
    clips: dict[str, PlayableAudio] = {}
    for line in lines:
        if line.key in clips:
            continue
        if needs_synth(line, cache, force=force):
            cache[line.key] = synth(line)
        clips[line.key] = cache[line.key]
    return clips


def stitch(script: Script, clips: dict[str, PlayableAudio]) -> PlayableAudio:
    """Lay the clips out in order, with a gap between sentences.

    The gap goes *before* each sentence rather than after, so the track never ends
    on silence.
    """
    from pydub import AudioSegment

    track = AudioSegment.empty()
    for section in script.sections:
        for index, line in enumerate(section):
            if len(track):
                gap = _GAP_MS if index else _SECTION_GAP_MS
                track += AudioSegment.silent(duration=gap)
            track += cast("AudioSegment", clips[line.key])
    return cast(PlayableAudio, track)


def run(args: argparse.Namespace) -> str:
    """Voice a clean transcript (dry run unless ``--render``).

    Raises:
        ValueError: If the transcript can't be voiced, or the quota won't cover it.
            Running out part-way would pay for clips and leave no MP3.
    """
    load_dotenv()
    transcript = Path(args.transcript)
    script = Script.parse(transcript.read_text(encoding="utf-8"))
    cache = AudioCache(audio_dir=SCRIPT_AUDIO_DIR)
    due = script.due(cache, force=args.force)
    cost = sum(len(line.spoken) for line in due)
    quota = get_quota()
    report = _report(script, len(due), cost, quota)
    if not args.render:
        return f"{report}\n\nDry run: nothing synthesised. Re-run with --render."
    if quota and not quota.covers(cost):
        raise ValueError(f"not enough credits, so nothing was synthesised.\n{report}")

    synth = ElevenLabsSynthesiser(make_client(), voice_map(Speaker))
    clips = synthesise(script.lines, synth, cache, force=args.force)
    track = cast("AudioSegment", stitch(script, clips))
    mp3 = transcript.with_name(transcript.stem + CONVERSATION_SUFFIX)
    # What a phone's player shows, since every lesson's file has the same name.
    tags = {"title": f"{transcript.stem} {script.title}"}
    track.export(str(mp3), format="mp3", bitrate="128k", tags=tags)
    minutes, seconds = divmod(len(track) // 1000, 60)
    return f"{report}\n\nWritten: {mp3}  ({minutes}m {seconds:02d}s)"


def _report(script: Script, clips: int, cost: int, quota: Quota | None) -> str:
    left = (
        f"{quota.remaining:,} of {quota.limit:,} ({quota.tier})"
        if quota
        else "unknown (no permission, or offline)"
    )
    return "\n".join(
        [
            f"Sentences: {len(script.lines)} in {len(script.sections)} sections",
            f"To synth:  {clips} clips, {cost:,} credits ({TTS_MODEL_ID})",
            f"Left:      {left}",
        ]
    )


def _title(block: str) -> str:
    """The Arabic title, once nothing but the date is found beneath it."""
    first, *rest = block.split(_SENTENCE_BREAK)
    title = _heading(first)
    for paragraph in rest:
        if not paragraph.startswith(_DATE_FIELD) or "\n" in paragraph.strip():
            raise ValueError(f"expected two blank lines before: {paragraph!r}")
    return title


def _heading(paragraph: str) -> str:
    """The Arabic line of a title or heading."""
    heading = _arabic(paragraph)
    if _SENTENCE_END.search(heading):
        raise ValueError(f"expected a heading, but this is a sentence: {heading!r}")
    return heading


def _lines(section: str) -> list[Line]:
    """The sentences under one heading, each said by whoever's turn it is."""
    first, *sentences = section.strip().split(_SENTENCE_BREAK)
    heading = _heading(first)
    if not sentences:
        raise ValueError(f"no sentences under: {heading!r}")
    lines: list[Line] = []
    speaker: Speaker | None = None
    for sentence in sentences:
        text = _arabic(sentence)
        label = _LABEL.fullmatch(text)
        if label and _is_label(label["label"]):
            speaker, text = Speaker.from_label(label["label"]), label["text"]
        if speaker is None:
            raise ValueError(f"no speaker for: {text!r}")
        if text.startswith(tuple(each.label for each in Speaker)):
            raise ValueError(f"expected a colon after one speaker's name: {text!r}")
        if _UNSPEAKABLE.search(text):
            raise ValueError(f"digits, English or brackets in the Arabic: {text!r}")
        if not _SENTENCE_END.search(text):
            raise ValueError(f"no punctuation at the end of: {text!r}")
        lines.append(Line(speaker, text))
    return lines


def _arabic(paragraph: str) -> str:
    """The Arabic line of a heading or a sentence, which has one English line."""
    if not paragraph.strip():
        raise ValueError("one blank line too many, or one with spaces in it")
    arabic, *english = paragraph.strip().splitlines()
    if len(english) != 1 or not _ENGLISH.search(english[0]):
        raise ValueError(f"expected one line of English beneath: {arabic!r}")
    return arabic.strip().lstrip(_DIRECTION_MARKS)


def _is_label(text: str) -> bool:
    unvowelled = any(
        _letters(word) and not _VOWELS.search(word) for word in text.split()
    )
    return unvowelled or any(_letters(text) == _letters(s.label) for s in Speaker)


def _letters(text: str) -> str:
    """The text without its vowels, punctuation or spaces."""
    return "".join(filter(str.isalpha, text))
