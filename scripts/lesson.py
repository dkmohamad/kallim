"""A recorded lesson, and the steps from its recording to a clean transcript.

``prepare`` does everything up to a raw transcript for the oldest lesson
waiting. Claude cleans that transcript, and ``finish`` saves the result, or
``stop`` leaves a note that keeps the lesson from being tried again. The daily
cloud task runs them in order.

Where lessons are kept is behind ``LessonStorage``; ``cli.py`` chooses which one.
"""

import argparse
import datetime
import logging
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import NewType, Protocol

from .config import TRANSCRIPTS_DIR
from .extract_audio import extract_audio
from .model import DamagedError
from .transcribe import RAW_SUFFIX, TURN_PREFIX, transcribe
from .utils import setup_logging

__all__ = [
    "Lesson",
    "LessonId",
    "LessonStorage",
    "Part",
    "prepare",
    "run_finish",
    "run_prepare",
    "run_stop",
]

logger = logging.getLogger(__name__)

LessonId = NewType("LessonId", str)


class Part(StrEnum):
    """One of the things kept for a lesson."""

    RECORDING = "recording"
    AUDIO = "audio"
    RAW = "raw"
    TRANSCRIPT = "transcript"
    PROBLEM = "problem"


@dataclass(frozen=True, slots=True)
class Lesson:
    """One lesson, and which of its parts exist so far."""

    id: LessonId
    date: datetime.date
    parts: frozenset[Part]

    @property
    def is_closed(self) -> bool:
        """Finished, or set aside because of a problem."""
        return not self.parts.isdisjoint({Part.TRANSCRIPT, Part.PROBLEM})

    @property
    def is_due(self) -> bool:
        """Something to work from, and not closed yet."""
        return bool(self.parts) and not self.is_closed


class LessonStorage(Protocol):
    """Where lessons are loaded from and saved to.

    ``load`` and ``save`` raise DamagedError if the copy is damaged. ``lessons`` logs
    and leaves out any lesson it can't read.
    """

    def lessons(self) -> list[Lesson]:
        """Every lesson that can be read."""
        ...

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Copy a part to a local file (LookupError if the lesson has none)."""
        ...

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Keep a local file as a part (FileExistsError if there is one)."""
        ...


def prepare(storage: LessonStorage, lesson: Lesson, work: Path) -> Path:
    """Get a lesson's raw transcript, saving each step's result in storage.

    A lesson isn't paid for again while its raw transcript is in storage or in
    ``work``. A PROBLEM note sets it aside if ffmpeg can't read all of its
    recording, if its MP3 is damaged on the way into storage, or if transcribing it
    or saving the raw transcript fails. Any other failure, a damaged download
    included, just fails the run, and the lesson is tried again next time.
    """
    raw = work / f"{lesson.date}{RAW_SUFFIX}"
    if Part.RAW in lesson.parts:
        storage.load(lesson.id, Part.RAW, raw)
        return raw
    if not raw.exists():
        audio = _audio(storage, lesson, work)
        with _setting_aside(storage, lesson, work):
            transcribe(audio, raw)
    with _setting_aside(storage, lesson, work):
        storage.save(lesson.id, Part.RAW, raw)
    return raw


def run_prepare(storage: LessonStorage, _args: argparse.Namespace) -> str:
    """Prepare the oldest waiting lesson, and say what to do next."""
    setup_logging()
    due = sorted(
        (lesson for lesson in storage.lessons() if lesson.is_due),
        key=lambda lesson: lesson.date,
    )
    if not due:
        return "Nothing due."
    lesson, *rest = due
    work = TRANSCRIPTS_DIR / lesson.id
    work.mkdir(parents=True, exist_ok=True)
    raw = prepare(storage, lesson, work)
    clean = raw.with_name(f"{lesson.date}.txt")
    return "\n".join(
        [
            f"Raw transcript: {raw}",
            f"Clean it with the clean-transcript skill, into: {clean}",
            f"Then run: uv run kallim lesson finish {lesson.id} {clean}",
            "If it can't be cleaned, write why in a file and run: "
            f"uv run kallim lesson stop {lesson.id} <file>",
            f"Still waiting: {len(rest)}",
        ]
    )


def run_finish(storage: LessonStorage, args: argparse.Namespace) -> str:
    """Save a lesson's clean transcript, which closes the lesson.

    Raises:
        ValueError: If the file is empty, or is still the raw transcript.
    """
    transcript = Path(args.transcript)
    text = transcript.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{transcript} is empty")
    if any(line.startswith(TURN_PREFIX) for line in text.splitlines()):
        raise ValueError(f"{transcript} still has the raw transcript's speaker labels")
    storage.save(LessonId(args.lesson), Part.TRANSCRIPT, transcript)
    return "Saved the transcript."


def run_stop(storage: LessonStorage, args: argparse.Namespace) -> str:
    """Save a note on a lesson, so that it isn't tried again."""
    storage.save(LessonId(args.lesson), Part.PROBLEM, Path(args.note))
    return "Saved the note."


@contextmanager
def _setting_aside(
    storage: LessonStorage,
    lesson: Lesson,
    work: Path,
    on: type[Exception] = Exception,
) -> Generator[None]:
    """Save a PROBLEM note if the step inside raises ``on``, and still fail the run.

    The note keeps the lesson from being tried, and perhaps paid for, every day.
    """
    try:
        yield
    except on as error:
        note = work / "problem.txt"
        note.write_text(
            f"This lesson stopped with an error:\n\n{type(error).__name__}: {error}"
            "\n\nDelete this note to try the lesson again. If there is no raw"
            " transcript beside it, that pays for a transcription.\n",
            encoding="utf-8",
        )
        storage.save(lesson.id, Part.PROBLEM, note)
        raise


def _audio(storage: LessonStorage, lesson: Lesson, work: Path) -> Path:
    """The lesson's MP3, made from its recording unless it already exists."""
    audio = work / f"{lesson.date}.mp3"
    if Part.AUDIO in lesson.parts:
        storage.load(lesson.id, Part.AUDIO, audio)
        return audio
    recording = work / "recording"
    logger.info("Loading the recording")
    storage.load(lesson.id, Part.RECORDING, recording)
    # Only damage: a missing ffmpeg or a storage fault isn't the lesson's problem.
    with _setting_aside(storage, lesson, work, on=DamagedError):
        extract_audio(recording, audio)
        storage.save(lesson.id, Part.AUDIO, audio)
    return audio
