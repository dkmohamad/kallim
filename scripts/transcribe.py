"""Kallim — transcribe a lesson recording into a raw transcript.

Takes any audio or video that ffmpeg can read, makes an MP3 of it unless it is one
already, and writes one paragraph per speaker turn::

    SPEAKER S1: ...

    SPEAKER S2: ...

This is the layout ``distil-lesson`` and ``clean-transcript`` expect of a raw
transcript. ``S?`` marks speech with no identified speaker. Nothing is tidied:
``distil-lesson`` looks for a learner's broken attempts.
"""

import argparse
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from dotenv import load_dotenv

from .audio import make_client, transcribe_recording
from .config import TRANSCRIPTS_DIR
from .extract_audio import extract_audio
from .model import SpokenWord
from .utils import setup_logging

__all__ = [
    "MP3_SUFFIX",
    "RAW_SUFFIX",
    "TURN_PREFIX",
    "Turn",
    "run",
    "transcribe",
    "turns",
]

logger = logging.getLogger(__name__)

# What a raw transcript's file name ends with, after its recording or date.
RAW_SUFFIX = "-raw.txt"

# What each turn in a raw transcript starts with, before its speaker's label.
TURN_PREFIX = "SPEAKER "

# What the MP3's file name ends with, after the same recording or date.
MP3_SUFFIX = ".mp3"


@dataclass(frozen=True, slots=True)
class Turn:
    """One unbroken stretch of speech by one speaker."""

    speaker: str
    text: str

    def __str__(self) -> str:
        return f"{TURN_PREFIX}{self.speaker}: {self.text}"


# Labels speech the transcriber could not attribute, so that it never reads as
# another person in the lesson.
_UNKNOWN_SPEAKER = "S?"


def turns(words: Iterable[SpokenWord]) -> Iterator[Turn]:
    """Group transcribed words into turns, one per change of speaker.

    Speakers are labelled S1, S2, … in the order they first speak. Spacing
    never starts a turn, whoever it is attributed to.
    """
    labels: dict[str | None, str] = {None: _UNKNOWN_SPEAKER}
    spoken = (word for word in words if word.text.strip())
    for speaker_id, group in groupby(spoken, key=lambda word: word.speaker_id):
        label = labels.setdefault(speaker_id, f"S{len(labels)}")
        yield Turn(label, " ".join(word.text.strip() for word in group))


def transcribe(recording: Path, output: Path) -> int:
    """Write a recording's raw transcript, and return its number of turns.

    An MP3 is made beside the transcript first, unless the recording is one. This
    is the billed step.

    Raises:
        OSError: If ffmpeg can't read all of the recording. Nothing is sent.
        ValueError: If no speech was found.
    """
    # Before the call, so an output directory that can't be created costs nothing.
    output.parent.mkdir(parents=True, exist_ok=True)
    audio = recording
    if recording.suffix.lower() != MP3_SUFFIX:
        audio = output.with_name(_name_without_suffix(output) + MP3_SUFFIX)
        extract_audio(recording, audio)
    client = make_client()
    # From here on, a failure may still have been billed.
    logger.info("Sending %s to ElevenLabs", audio)
    words = transcribe_recording(client, audio)
    spoken = [str(turn) for turn in turns(words)]
    if not spoken:
        raise ValueError(f"no speech found in {recording}")
    output.write_text("\n\n".join(spoken) + "\n", encoding="utf-8")
    return len(spoken)


def run(args: argparse.Namespace) -> str:
    """Transcribe a recording and write its raw transcript."""
    recording = Path(args.recording)
    output = Path(args.output or TRANSCRIPTS_DIR / f"{recording.stem}{RAW_SUFFIX}")
    if output.exists() and not args.force:
        return (
            f"Nothing sent: {output} already exists.\n"
            "Use --output if this is a different recording, or --force to "
            "transcribe it again and replace that file."
        )

    load_dotenv()
    setup_logging()
    return f"Written: {output}  ({transcribe(recording, output)} turns)"


def _name_without_suffix(output: Path) -> str:
    if output.name.endswith(RAW_SUFFIX):
        return output.name.removesuffix(RAW_SUFFIX)
    return output.stem
