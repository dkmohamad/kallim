"""Recorded lessons, copied out of storage to work on and saved back.

``fetch`` copies the oldest lesson waiting into a local folder, and ``push`` puts
what was made there back with the lesson. What happens in between isn't decided
here: the caller transcribes, cleans, voices and writes the notes. ``push`` only
refuses a transcript that isn't finished, because it can't be replaced, and a file
it doesn't know.

Where lessons are kept is behind ``LessonStorage``; ``cli.py`` chooses which one.
"""

import argparse
import datetime
import re
from dataclasses import dataclass
from enum import StrEnum
from itertools import zip_longest
from pathlib import Path
from typing import NewType, Protocol

from .config import TRANSCRIPTS_DIR
from .model import Register, Speaker
from .transcribe import MP3_SUFFIX, RAW_SUFFIX
from .transcript import TURN_ENDS, Transcript
from .utils import setup_logging

__all__ = [
    "Lesson",
    "LessonId",
    "LessonStorage",
    "Part",
    "Status",
    "fetch",
    "push",
    "run_fetch",
    "run_push",
]

LessonId = NewType("LessonId", str)


class Part(StrEnum):
    """One of the things kept for a lesson, in the order they are made."""

    RECORDING = "recording"
    AUDIO = "audio"
    RAW = "raw transcript"
    TRANSCRIPT = "transcript"
    CONVERSATION = "conversation"
    NOTES = "notes"


class Status(StrEnum):
    """Where a lesson has got to."""

    WAITING = "waiting"
    DONE = "done"
    FAILED = "failed"
    NOT_A_LESSON = "not a lesson"


# What a part's file name ends with in the local folder, after the lesson's date.
_SUFFIXES = {
    Part.RECORDING: ".recording",
    Part.AUDIO: MP3_SUFFIX,
    Part.RAW: RAW_SUFFIX,
    Part.TRANSCRIPT: ".txt",
    Part.CONVERSATION: "-conversation.mp3",
    Part.NOTES: "-notes.txt",
}

# What no voice can say, in either language: Markdown marks and brackets anywhere, and
# the mark or number that starts a list item.
_UNSAYABLE = re.compile(r"[*_`#|~<>(){}\[\]]")
_LIST_ITEM = re.compile(r"[-+•–—]|\d{1,2}[.)]\s")
_ARABIC = re.compile(r"[\u0620-\u064a]")
_NOT_ARABIC = re.compile(r"[A-Za-zÀ-ɏ\d]")

# What every sentence of a transcript ends in, and no heading does.
_SENTENCE_END = re.compile(r"[.؟!،؛:…]»?$")

# What a lesson can be worked from, the furthest along first, so that no step is
# paid for twice.
_SOURCES = (Part.TRANSCRIPT, Part.RAW, Part.AUDIO, Part.RECORDING)

# What was paid for goes first, with the transcript the conversation was made from.
# The recording is already there.
_PUSH_ORDER = (
    Part.RAW,
    Part.TRANSCRIPT,
    Part.CONVERSATION,
    Part.AUDIO,
    Part.NOTES,
)


@dataclass(frozen=True, slots=True)
class Lesson:
    """One lesson, and which of its parts are in storage so far."""

    id: LessonId
    date: datetime.date
    parts: frozenset[Part]
    status: Status

    @property
    def is_waiting(self) -> bool:
        """Something to work from, and not yet dealt with."""
        return self.status is Status.WAITING and not self.parts.isdisjoint(_SOURCES)

    @property
    def source(self) -> Part:
        """The part to work from (StopIteration if the lesson isn't waiting)."""
        return next(part for part in _SOURCES if part in self.parts)

    def path(self, part: Part, folder: Path) -> Path:
        """Where a part goes in the lesson's local folder."""
        return folder / f"{self.date}{_SUFFIXES[part]}"


class LessonStorage(Protocol):
    """Where lessons are loaded from and saved to.

    ``load`` and ``save`` raise OSError if the copy is damaged. ``lessons`` logs
    and leaves out any lesson it can't read.
    """

    def lessons(self) -> list[Lesson]:
        """Every lesson that can be read."""
        ...

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Copy a part to a local file (LookupError if the lesson has none)."""
        ...

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Keep a local file as a part.

        Notes replace the ones there. Any other part that is already there is a
        FileExistsError.
        """
        ...

    def set_status(self, lesson_id: LessonId, status: Status) -> None:
        """Record where the lesson has got to."""
        ...


def fetch(storage: LessonStorage, lesson: Lesson, folder: Path) -> Path:
    """Copy what there is to work from into the folder, and return its path.

    Notes already written about the lesson come too, so they can be added to.
    """
    folder.mkdir(parents=True, exist_ok=True)
    if Part.NOTES in lesson.parts:
        storage.load(lesson.id, Part.NOTES, lesson.path(Part.NOTES, folder))
    path = lesson.path(lesson.source, folder)
    storage.load(lesson.id, lesson.source, path)
    return path


def push(storage: LessonStorage, lesson: Lesson, folder: Path) -> list[Part]:
    """Save every new file in the folder to storage, and return the parts saved.

    A part already in storage is left as it is, so this can be run after each step.
    The notes are the exception: they were fetched to be added to.

    Raises:
        ValueError: If the transcript isn't finished, since it couldn't be replaced
            once saved, or if a file in the folder isn't one of the lesson's, since
            it would be lost.
    """
    here = [part for part in _PUSH_ORDER if lesson.path(part, folder).exists()]
    new = [p for p in here if p not in lesson.parts or p is Part.NOTES]
    # Before the checks, so that a refused push never costs the paid transcript.
    if Part.RAW in new:
        storage.save(lesson.id, Part.RAW, lesson.path(Part.RAW, folder))
    strays = set(folder.iterdir()) - {lesson.path(part, folder) for part in Part}
    if strays:
        names = ", ".join(sorted(path.name for path in strays))
        raise ValueError(f"not part of the {lesson.date} lesson: {names}")
    if Part.TRANSCRIPT in new:
        transcript = lesson.path(Part.TRANSCRIPT, folder)
        try:
            _check(transcript.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"{transcript}: {error}") from error
    for part in new:
        if part is not Part.RAW:
            storage.save(lesson.id, part, lesson.path(part, folder))
    return new


def _check(text: str) -> None:
    """Check that a transcript is ready to keep.

    Raises:
        ValueError: If it can't be read aloud, nobody is named as speaking, a line has
            something in it that can't be said, Arabic and English don't alternate, a
            line is neither a sentence nor a heading, or a heading has nothing under it.
    """
    lines = Transcript.parse(text).lines
    if not any(isinstance(line.voice, Speaker) for line in lines):
        raise ValueError("nobody is named as speaking")
    for line in text.splitlines():
        if _UNSAYABLE.search(line):
            raise ValueError(f"a mark or bracket that can't be said: {line!r}")
        if _ARABIC.search(line) and _NOT_ARABIC.search(line):
            raise ValueError(f"English or a figure on a line of Arabic: {line!r}")
    for line in lines:
        if _LIST_ITEM.match(line.text):
            raise ValueError(f"a list mark or number that can't be said: {line.text!r}")
    heading = None
    for arabic, english in zip_longest(lines[::2], lines[1::2]):
        if arabic.voice == Register.ENGLISH:
            raise ValueError(f"no Arabic above {arabic.text!r}")
        if not english or english.voice != Register.ENGLISH or english.blanks:
            raise ValueError(f"no English under {arabic.text!r}")
        ends_as_sentence = bool(_SENTENCE_END.search(arabic.text))
        set_apart = arabic is lines[0] or arabic.blanks >= TURN_ENDS
        has_speaker = isinstance(arabic.voice, Speaker)
        if ends_as_sentence != has_speaker or not (has_speaker or set_apart):
            raise ValueError(
                f"neither a sentence, with a speaker and punctuation at its end, nor a "
                f"heading, with two blank lines before it and neither: {arabic.text!r}"
            )
        if heading and not has_speaker:
            break
        heading = None if has_speaker else arabic.text
    if heading:
        raise ValueError(f"no sentences under {heading!r}")


def run_fetch(storage: LessonStorage, _args: argparse.Namespace) -> str:
    """Fetch the oldest lesson waiting, and say where each of its files goes."""
    setup_logging()
    waiting = sorted(
        (lesson for lesson in storage.lessons() if lesson.is_waiting),
        key=lambda lesson: lesson.date,
    )
    if not waiting:
        return "Nothing waiting."
    lesson, *rest = waiting
    folder = TRANSCRIPTS_DIR / lesson.id
    fetched = fetch(storage, lesson, folder)
    made = (Part.RAW, Part.TRANSCRIPT, Part.CONVERSATION)
    if lesson.source in made:
        made = made[made.index(lesson.source) + 1 :]
    return "\n".join(
        [
            f"Fetched the {lesson.source}: {fetched}",
            f"Folder: {folder}",
            *(
                f"  {part}: {lesson.path(part, folder)}"
                for part in made
                if part not in lesson.parts
            ),
            f"  {Part.NOTES}: {lesson.path(Part.NOTES, folder)}"
            + (" (add to what is there)" if Part.NOTES in lesson.parts else ""),
            f"Already in storage: {', '.join(sorted(lesson.parts))}",
            f"Still waiting after this one: {len(rest)}",
        ]
    )


def run_push(storage: LessonStorage, args: argparse.Namespace) -> str:
    """Push the new files in a folder that ``fetch`` made, then any status given.

    Raises:
        LookupError: If the folder isn't one of the lessons in storage.
        ValueError: If the lesson is called done with no conversation saved.
    """
    setup_logging()
    folder = Path(args.folder).resolve()
    lesson = next((each for each in storage.lessons() if each.id == folder.name), None)
    if lesson is None:
        raise LookupError(f"no lesson in storage for {folder}")
    pushed = push(storage, lesson, folder)
    done = f"Pushed: {', '.join(pushed)}." if pushed else "Nothing new to push."
    kept = [
        part
        for part in Part
        if part in lesson.parts
        and part not in pushed
        and lesson.path(part, folder).exists()
    ]
    if kept:
        done += f" Already in storage, not replaced: {', '.join(kept)}."
    # Last, because it says that everything else is safe.
    if args.status:
        saved = lesson.parts.union(pushed)
        if args.status == Status.DONE and Part.CONVERSATION not in saved:
            raise ValueError(f"{done} Not done: it has no conversation.")
        storage.set_status(lesson.id, Status(args.status))
        return f"{done} Status: {args.status}."
    return f"{done} Status unchanged: {lesson.status}."
