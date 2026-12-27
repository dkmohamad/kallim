"""Recorded lessons, copied out of storage to work on and saved back.

``fetch`` copies the oldest lesson waiting into a local folder, and ``push`` puts
what was made there back with the lesson. What happens in between isn't decided
here: the caller transcribes, cleans, voices and writes the notes.

Where lessons are kept is behind ``LessonStorage``; ``cli.py`` chooses which one.
"""

import argparse
import datetime
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import NewType, Protocol

from .config import TRANSCRIPTS_DIR
from .script import CONVERSATION_SUFFIX, Script
from .transcribe import MP3_SUFFIX, RAW_SUFFIX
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
    Part.CONVERSATION: CONVERSATION_SUFFIX,
    Part.NOTES: "-notes.txt",
}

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
        ValueError: If the transcript can't be voiced, since it couldn't be replaced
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
            Script.parse(transcript.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"{transcript}: {error}") from error
    for part in new:
        if part is not Part.RAW:
            storage.save(lesson.id, part, lesson.path(part, folder))
    return new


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
