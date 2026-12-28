"""A text to read aloud: which voice says each line, and the silence before it.

The text decides everything that is heard, in the order it is written:

- A line whose first letter is Arabic is said in the MSA voice, and one whose first
  letter is Latin in the English voice. The label, if there is one, doesn't count.
- A label at the start of a line (``ديفيد:``, ``Iraqi:``) gives its Arabic, and the
  Arabic after it, another voice, until another label or two blank lines.
  ``English:`` is for its own line only.
- A line with no letters, such as a year, is said in the voice of the line before it.
- Each blank line is a silence.

Nothing else is required of a text, and no words in it are left unsaid but its labels.
A line with no letter or number in it is a blank line.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from .model import Register, Speaker, audio_key
from .utils import normalize_arabic

__all__ = ["LABELS", "TURN_ENDS", "Line", "Transcript"]

type Voice = Register | Speaker

# What a line can start with, before a colon, to say whose voice it is in.
LABELS: dict[str, Voice] = {
    **{speaker.label: speaker for speaker in Speaker},
    "Iraqi": Register.IRAQI,
    "Egyptian": Register.EGYPTIAN,
    "MSA": Register.MSA,
    "English": Register.ENGLISH,
}

# By the label without its vowels, so that one written with fewer is still known.
_VOICES = {normalize_arabic(label).casefold(): voice for label, voice in LABELS.items()}

_NAMES = {normalize_arabic(speaker.label) for speaker in Speaker}

_LABEL = re.compile(r"(?P<label>[^:]+?)\s*:\s*(?P<text>.*)")
_VOWELS = re.compile(r"[ً-ْ]")
_ARABIC_LETTER = re.compile(r"[ء-ي]")

# This many blank lines end a turn, so a heading isn't said by the last speaker.
TURN_ENDS = 2


@dataclass(frozen=True, slots=True)
class Line:
    """One line to say. Satisfies ``Speech``."""

    voice: Voice
    text: str
    blanks: int = 0
    """How many blank lines come before it."""

    @property
    def spoken(self) -> str:
        """The whole line: nothing in it is left unsaid."""
        return self.text

    @property
    def key(self) -> str:
        """The name of this line's clip, which is the bank's if it is also a chunk."""
        return audio_key(self.voice, self.text)


@dataclass(frozen=True, slots=True)
class Transcript:
    """A text's lines, in the order they are said."""

    lines: Sequence[Line]

    @classmethod
    def parse(cls, text: str) -> Transcript:
        """Read a text.

        Raises:
            ValueError: If there is nothing to say, a line has two labels, or a text
                with labels has one that isn't known, which would be read out. In a
                text with no known label, a colon is just a colon.
        """
        written = [_visible(line) for line in text.splitlines()]
        has_labels = any(_label(line) for line in written)
        turn: Voice = Register.MSA
        lines: list[Line] = []
        blanks = 0
        for line in written:
            if not any(map(str.isalnum, line)):
                blanks += 1
                continue
            if blanks >= TURN_ENDS:
                turn = Register.MSA
            label = _label(line)
            if has_labels and not label:
                _refuse_unknown_label(line)
            voice, said = label or (None, line)
            if not said:
                raise ValueError(f"nothing to say after the label: {line!r}")
            # After English: it is only text, which is how compose writes such a gloss.
            if voice != Register.ENGLISH and _label(said):
                raise ValueError(f"two labels on one line: {line!r}")
            # An English label is for its own line: the turn is an Arabic voice.
            if voice and voice != Register.ENGLISH:
                turn = voice
            english = _is_english(said)
            if voice == Register.ENGLISH or english:
                voice = Register.ENGLISH
            elif english is None and not label and lines:
                voice = lines[-1].voice
            else:
                voice = turn
            lines.append(Line(voice, said, blanks))
            blanks = 0
        if not lines:
            raise ValueError("nothing to say")
        return cls(lines)


def _label(line: str) -> tuple[Voice, str] | None:
    """The voice a line's label names and the words after it, if it has one."""
    match = _LABEL.fullmatch(line)
    voice = _VOICES.get(normalize_arabic(match["label"]).casefold()) if match else None
    if match is None or voice is None:
        return None
    return voice, _visible(match["text"])


def _visible(text: str) -> str:
    """The text without the spaces and invisible marks an editor can leave around it."""
    unseen = {c for c in text if c.isspace() or unicodedata.category(c) == "Cf"}
    return text.strip("".join(unseen))


def _refuse_unknown_label(line: str) -> None:
    """Refuse a line that starts with an unknown label, or a name with no colon.

    A label is written without all its vowels and a sentence with them, so Arabic
    before a colon with a bare word in it is a label. So is English before a colon
    with Arabic after it. A name is a label too, unless it ends in a vowel or
    punctuation, as it would in a sentence.
    """
    match = _LABEL.fullmatch(line)
    if match and (
        any(
            _ARABIC_LETTER.search(word) and not _VOWELS.search(word)
            for word in match["label"].split()
        )
        or (_is_english(match["label"]) and _is_english(match["text"]) is False)
    ):
        known = ", ".join(LABELS)
        raise ValueError(f"no voice for {match['label']!r}, only for {known}: {line!r}")
    name = _visible(line.split()[0])
    if normalize_arabic(name) in _NAMES and name[-1].isalpha():
        raise ValueError(f"expected a colon after one speaker's name: {line!r}")


def _is_english(text: str) -> bool | None:
    """Whether the first letter that is Latin or Arabic is a Latin one.

    None if there is neither, as in a number. Transliteration counts as Latin,
    accents and all, and its ``ʿ`` as neither.
    """
    for letter in filter(str.isalpha, text):
        script = unicodedata.name(letter, "").partition(" ")[0]
        if script in ("LATIN", "ARABIC"):
            return script == "LATIN"
    return None
