"""Tests for copying a lesson out of storage and saving what is made from it."""

import argparse
import datetime
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from kallim import lesson as lesson_module
from kallim import transcribe as transcribe_module
from kallim.config import PROJECT_ROOT
from kallim.lesson import (
    Lesson,
    LessonId,
    Part,
    Status,
    fetch,
    push,
    run_fetch,
    run_push,
)
from kallim.model import Register
from kallim.transcribe import transcribe
from kallim.transcript import Transcript

_CLEAN = """الْمُقَدِّمَةُ
Introduction

ديفيد: نَعَمْ.
Yes.

أَنَا هُنَا.
I'm here.


فِي السُّوقِ
At the market

المعلِّمة: قَالَ: «لَا.»
He said no.
"""


def _lesson(
    *parts: Part, date: str = "2026-12-16", status: Status = Status.WAITING
) -> Lesson:
    return Lesson(
        LessonId(date), datetime.date.fromisoformat(date), frozenset(parts), status
    )


class _MemoryStorage:
    """A LessonStorage in memory, which can be told to refuse a part."""

    def __init__(self, *lessons: Lesson, refuses: Part | None = None) -> None:
        self._lessons = lessons
        self._refuses = refuses
        self.saved: dict[Part, str] = {}
        self.status: Status | None = None

    def lessons(self) -> list[Lesson]:
        return list(self._lessons)

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        path.write_text(f"{part} of {lesson_id}", encoding="utf-8")

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        if part is self._refuses:
            raise OSError(f"can't save {part}")
        self.saved[part] = path.read_text(encoding="utf-8")

    def set_status(self, lesson_id: LessonId, status: Status) -> None:
        self.status = status


def test_lesson_should_wait_until_it_has_a_status() -> None:
    """A lesson is picked up once recorded, and dropped once it is dealt with.

    A lesson that failed is dealt with too, or it would be paid for every day. One
    that got part-way is still waiting, even if its recording has been deleted, and
    a transcript alone can still be voiced. Notes are free text and decide nothing.
    """
    assert _lesson(Part.RECORDING).is_waiting
    assert _lesson(Part.RAW, Part.NOTES).is_waiting
    assert _lesson(Part.TRANSCRIPT).is_waiting
    assert not _lesson(Part.RECORDING, status=Status.DONE).is_waiting
    assert not _lesson(Part.RECORDING, status=Status.FAILED).is_waiting
    assert not _lesson(Part.NOTES).is_waiting


@pytest.mark.parametrize(
    ("parts", "name"),
    [
        ({Part.RECORDING}, "2026-12-16.recording"),
        ({Part.RECORDING, Part.AUDIO}, "2026-12-16.mp3"),
        ({Part.RECORDING, Part.AUDIO, Part.RAW}, "2026-12-16-raw.txt"),
        ({Part.RECORDING, Part.RAW, Part.TRANSCRIPT}, "2026-12-16.txt"),
    ],
)
def test_fetch_should_copy_the_part_furthest_along(
    parts: set[Part], name: str, tmp_path: Path
) -> None:
    """Work already done is fetched instead of the recording, and not redone.

    A second clean transcript would differ from the one in storage, and the audio
    would be made from the wrong one.
    """
    path = fetch(_MemoryStorage(), _lesson(*parts), tmp_path / "new")

    assert path == tmp_path / "new" / name
    assert [file.name for file in path.parent.iterdir()] == [name]


def test_fetch_command_should_take_the_oldest_lesson_waiting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lessons are done oldest first, one a run, skipping those dealt with."""
    monkeypatch.setattr(lesson_module, "TRANSCRIPTS_DIR", tmp_path)
    storage = _MemoryStorage(
        _lesson(Part.RECORDING, date="2026-12-20"),
        _lesson(Part.RECORDING, date="2026-12-10"),
        _lesson(Part.RECORDING, date="2026-12-01", status=Status.DONE),
    )

    said = run_fetch(storage, argparse.Namespace())

    assert str(tmp_path / "2026-12-10" / "2026-12-10.recording") in said
    assert str(tmp_path / "2026-12-10" / "2026-12-10-raw.txt") in said
    assert "Already in storage: recording" in said
    assert "Still waiting after this one: 1" in said


def test_fetch_command_should_say_when_nothing_is_waiting() -> None:
    """A quiet day is reported, not treated as an error."""
    assert run_fetch(_MemoryStorage(), argparse.Namespace()) == "Nothing waiting."


def test_push_should_keep_only_what_is_new(tmp_path: Path) -> None:
    """New files are saved, and what storage already has is left as it is.

    Pushing after each step means a paid transcript is safe before it is cleaned.
    """
    lesson = _lesson(Part.RECORDING, Part.AUDIO)
    for name in ("2026-12-16.recording", "2026-12-16.mp3", "2026-12-16-raw.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    storage = _MemoryStorage()

    assert push(storage, lesson, tmp_path) == [Part.RAW]

    assert storage.saved == {Part.RAW: "2026-12-16-raw.txt"}


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "nothing to say"),
        ("SPEAKER S1: نعم\n", "nobody is named"),
        ("نَعَمْ.\nYes.\n", "nobody is named"),
        (_CLEAN.replace("ديفيد", "حسن"), "no voice for"),
        (_CLEAN.replace("ديفيد: ", ""), "neither a sentence.*'نَعَمْ.'"),
        (_CLEAN.replace("I'm here.\n", ""), "no English under 'أَنَا هُنَا.'"),
        (_CLEAN.replace("At the market\n", ""), "no English under 'فِي السُّوقِ'"),
        (_CLEAN.replace("He said no.\n", ""), "no English under 'قَالَ"),
        (_CLEAN.replace("Yes.", "\nYes."), "no English under 'نَعَمْ.'"),
        (_CLEAN.replace("Yes.", "Yes.\nIndeed."), "no Arabic above 'Indeed.'"),
        (_CLEAN.replace("أَنَا هُنَا.", "ديفيد: Okay."), "on a line of Arabic"),
        (_CLEAN.replace("\n\n\nفِي", "\n\nفِي"), "neither a sentence"),
        (_CLEAN.replace("أَنَا هُنَا.", "\nأَنَا هُنَا."), "neither a sentence.*'أَنَا هُنَا.'"),
        (_CLEAN.replace("أَنَا هُنَا.", "أَنَا هُنَا"), "neither a sentence"),
        (_CLEAN.replace("ديفيد: نَعَمْ.", "نَعَمْ"), "neither a sentence.*'نَعَمْ'"),
        (_CLEAN.replace("ديفيد:", "Iraqi:"), "on a line of Arabic"),
        (_CLEAN.replace("Yes.", "> Yes."), "can't be said: '> Yes.'"),
        (_CLEAN.replace("Yes.", "Yes (here)."), "can't be said"),
        (_CLEAN.replace("ديفيد: ", "ديفيد: - "), "can't be said"),
        (_CLEAN.replace("Yes.", "English: 1. Yes."), "can't be said"),
        (_CLEAN.replace("Yes.", "\u200e- Yes."), "can't be said"),
        (_CLEAN + "\n\nالْخَاتِمَةُ\nThe end\n", "no sentences under 'الْخَاتِمَةُ'"),
        (
            _CLEAN.replace("At the market\n", "At the market\n\n\nالْبَيْتُ\nThe house\n"),
            "no sentences under 'فِي السُّوقِ'",
        ),
        (_CLEAN.replace("الْمُقَدِّمَةُ", "# الْمُقَدِّمَةُ"), "can't be said"),
        (_CLEAN.replace("نَعَمْ.", "نَعَمْ 1."), "on a line of Arabic"),
        (_CLEAN.replace("هُنَا.", "هُنَا Zoom."), "on a line of Arabic"),
        (_CLEAN.replace("الْمُقَدِّمَةُ", "MSA: الْمُقَدِّمَةُ"), "on a line of Arabic"),
        (_CLEAN.replace("ديفيد:", "ديفيد: المعلِّمة:"), "two labels"),
    ],
)
def test_push_should_refuse_a_transcript_that_is_not_finished(
    text: str, reason: str, tmp_path: Path
) -> None:
    """It can't be replaced once it is saved, so it is refused while it can be fixed.

    An unlabelled sentence would be read in the headings' voice, and one with no
    English hasn't been translated.
    """
    (tmp_path / "2026-12-16.txt").write_text(text, encoding="utf-8")
    (tmp_path / "2026-12-16-notes.txt").write_text("Processed.", encoding="utf-8")
    storage = _MemoryStorage()

    with pytest.raises(ValueError, match=reason):
        push(storage, _lesson(Part.RAW), tmp_path)

    assert storage.saved == {}


def test_push_should_take_english_with_a_time_in_it(tmp_path: Path) -> None:
    """A number at the end of a sentence isn't one that starts a list."""
    clean = _CLEAN.replace("Yes.", "Yes, at 10:30. See you then: 7. Or 1995. Bye.")
    (tmp_path / "2026-12-16.txt").write_text(clean, encoding="utf-8")

    assert push(_MemoryStorage(), _lesson(Part.RAW), tmp_path)


def test_daily_task_should_strip_only_the_english_from_a_lesson(tmp_path: Path) -> None:
    """The task's own command decides what is voiced, so it must agree with speak.

    A line of English it missed would be read out and paid for.
    """
    instructions = (PROJECT_ROOT / "DEPLOYMENT.md").read_text(encoding="utf-8")
    command = re.search(r"`(LC_ALL=\S+ grep .+?) <the transcript>", instructions)
    assert command
    clean = tmp_path / "2026-12-16.txt"
    clean.write_text(_CLEAN, encoding="utf-8")

    stripped = subprocess.run(
        ["bash", "-c", f'{command[1]} "$1"', "_", str(clean)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout

    assert [(line.voice, line.text) for line in Transcript.parse(stripped).lines] == [
        (line.voice, line.text)
        for line in Transcript.parse(_CLEAN).lines
        if line.voice != Register.ENGLISH
    ]


def test_push_command_should_set_the_status_only_when_told(tmp_path: Path) -> None:
    """Pushing part-way through leaves the lesson waiting, and says so."""
    folder = tmp_path / "2026-12-16"
    folder.mkdir()
    storage = _MemoryStorage(_lesson(Part.RAW, Part.CONVERSATION))

    said = run_push(storage, argparse.Namespace(folder=str(folder), status=None))

    assert "Status unchanged: waiting" in said
    assert storage.status is None

    run_push(storage, argparse.Namespace(folder=str(folder), status="done"))

    assert storage.status is Status.DONE


def test_push_command_should_not_set_the_status_when_a_save_fails(
    tmp_path: Path,
) -> None:
    """A lesson marked done with its audio unsaved would never be looked at again."""
    folder = tmp_path / "2026-12-16"
    folder.mkdir()
    (folder / "2026-12-16-conversation.mp3").write_text("paid for", encoding="utf-8")
    storage = _MemoryStorage(_lesson(Part.RAW), refuses=Part.CONVERSATION)

    with pytest.raises(OSError, match="can't save"):
        run_push(storage, argparse.Namespace(folder=str(folder), status="done"))

    assert storage.status is None


def test_push_command_should_not_call_a_lesson_done_without_its_conversation(
    tmp_path: Path,
) -> None:
    """It would never be picked up again, and nobody would know why."""
    folder = tmp_path / "2026-12-16"
    folder.mkdir()
    storage = _MemoryStorage(_lesson(Part.RAW))

    with pytest.raises(ValueError, match="no conversation"):
        run_push(storage, argparse.Namespace(folder=str(folder), status="done"))
    assert storage.status is None

    run_push(storage, argparse.Namespace(folder=str(folder), status="failed"))
    assert storage.status is Status.FAILED


def test_fetch_command_should_not_ask_for_what_is_already_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A path for a conversation already saved would invite paying for another."""
    monkeypatch.setattr(lesson_module, "TRANSCRIPTS_DIR", tmp_path)
    storage = _MemoryStorage(_lesson(Part.TRANSCRIPT, Part.CONVERSATION, Part.NOTES))

    said = run_fetch(storage, argparse.Namespace())

    assert "-conversation.mp3" not in said
    assert "-raw.txt" not in said
    assert "-notes.txt (add to what is there)" in said


def test_notes_should_be_fetched_and_pushed_back(tmp_path: Path) -> None:
    """What the owner wrote in the notes is there to add to, and isn't lost."""
    lesson = _lesson(Part.RAW, Part.NOTES)
    storage = _MemoryStorage(lesson)

    fetch(storage, lesson, tmp_path)
    notes = lesson.path(Part.NOTES, tmp_path)
    with notes.open("a", encoding="utf-8") as file:
        file.write(", and more")

    assert push(storage, lesson, tmp_path) == [Part.NOTES]
    assert storage.saved == {Part.NOTES: "notes of 2026-12-16, and more"}


def test_push_command_should_refuse_a_folder_that_is_not_a_lesson(
    tmp_path: Path,
) -> None:
    """A mistyped folder is an error, not an empty success."""
    with pytest.raises(LookupError, match="no lesson in storage"):
        run_push(
            _MemoryStorage(), argparse.Namespace(folder=str(tmp_path), status=None)
        )


def _write_all(lesson: Lesson, folder: Path) -> None:
    for part in Part:
        text = _CLEAN if part is Part.TRANSCRIPT else part
        lesson.path(part, folder).write_text(text, encoding="utf-8")


def test_push_should_save_what_was_paid_for_first(tmp_path: Path) -> None:
    """A failed upload must not cost what was paid for, or it is paid for again."""
    lesson = _lesson(Part.RECORDING)
    _write_all(lesson, tmp_path)
    storage = _MemoryStorage(refuses=Part.AUDIO)

    with pytest.raises(OSError, match="can't save audio"):
        push(storage, lesson, tmp_path)

    assert set(storage.saved) == {Part.RAW, Part.TRANSCRIPT, Part.CONVERSATION}


def test_push_should_refuse_a_file_it_does_not_know(tmp_path: Path) -> None:
    """A misnamed transcript is an error, or it would be lost with the machine.

    The raw transcript is saved all the same, because it was paid for.
    """
    (tmp_path / "2026-12-16-clean.txt").write_text("نَعَمْ.", encoding="utf-8")
    (tmp_path / "2026-12-16-raw.txt").write_text("paid for", encoding="utf-8")
    storage = _MemoryStorage()

    with pytest.raises(ValueError, match="2026-12-16-clean.txt"):
        push(storage, _lesson(Part.RECORDING), tmp_path)

    assert storage.saved == {Part.RAW: "paid for"}


def test_push_command_should_say_what_was_not_replaced(tmp_path: Path) -> None:
    """A conversation voiced a second time is never dropped without a word."""
    folder = tmp_path / "2026-12-16"
    folder.mkdir()
    (folder / "2026-12-16-conversation.mp3").write_text("paid for", encoding="utf-8")
    storage = _MemoryStorage(_lesson(Part.RAW, Part.CONVERSATION))

    said = run_push(storage, argparse.Namespace(folder=str(folder), status=None))

    assert "not replaced: conversation" in said
    assert storage.saved == {}


def test_a_fetched_recording_should_be_transcribed_and_pushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What ``transcribe`` writes is what ``push`` looks for.

    The two name the MP3 and the raw transcript separately. If they disagreed, a
    paid transcript would be left behind.
    """
    lesson = _lesson(Part.RECORDING)
    storage = _MemoryStorage(lesson)

    def extract(_recording: Path, audio: Path) -> None:
        audio.write_text("mp3", encoding="utf-8")

    def send(_client: object, _audio: Path) -> list[SimpleNamespace]:
        return [SimpleNamespace(text="نعم", speaker_id="speaker_0")]

    monkeypatch.setattr(transcribe_module, "make_client", lambda: None)
    monkeypatch.setattr(transcribe_module, "extract_audio", extract)
    monkeypatch.setattr(transcribe_module, "transcribe_recording", send)

    recording = fetch(storage, lesson, tmp_path)
    transcribe(recording, lesson.path(Part.RAW, tmp_path))
    push(storage, lesson, tmp_path)

    assert storage.saved == {Part.AUDIO: "mp3", Part.RAW: "SPEAKER S1: نعم\n"}
