"""Tests for copying a lesson out of storage and saving what is made from it."""

import argparse
import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import lesson as lesson_module
from scripts import transcribe as transcribe_module
from scripts.lesson import Lesson, LessonId, Part, fetch, push, run_fetch, run_push
from scripts.transcribe import transcribe


_CLEAN = """الدَّرْسُ
The Lesson


الْمُقَدِّمَةُ
Introduction

ديفيد: نَعَمْ.
Yes.
"""


def _lesson(*parts: Part, date: str = "2026-12-16") -> Lesson:
    return Lesson(LessonId(date), datetime.date.fromisoformat(date), frozenset(parts))


class _MemoryStorage:
    """A LessonStorage in memory, which can be told to refuse a part."""

    def __init__(self, *lessons: Lesson, refuses: Part | None = None) -> None:
        self._lessons = lessons
        self._refuses = refuses
        self.saved: dict[Part, str] = {}

    def lessons(self) -> list[Lesson]:
        return list(self._lessons)

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        path.write_text(f"{part} of {lesson_id}", encoding="utf-8")

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        if part is self._refuses:
            raise OSError(f"can't save {part}")
        self.saved[part] = path.read_text(encoding="utf-8")


def test_lesson_should_wait_until_it_has_notes() -> None:
    """A lesson is picked up once recorded, and dropped once it has notes.

    A lesson that failed has notes too, or it would be paid for every day. One
    that got part-way is still waiting, even if its recording has been deleted, and
    a transcript alone can still be voiced.
    """
    assert _lesson(Part.RECORDING).is_waiting
    assert _lesson(Part.RAW).is_waiting
    assert _lesson(Part.RAW, Part.TRANSCRIPT).is_waiting
    assert not _lesson(Part.RECORDING, Part.NOTES).is_waiting
    assert not _lesson().is_waiting
    assert _lesson(Part.TRANSCRIPT).is_waiting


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
        _lesson(Part.RECORDING, Part.NOTES, date="2026-12-01"),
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
    "text",
    ["", "SPEAKER S1: نعم\n", _CLEAN.replace("ديفيد", "حسن")],
    ids=["empty", "raw", "unknown speaker"],
)
def test_push_should_refuse_a_transcript_that_cannot_be_voiced(
    text: str, tmp_path: Path
) -> None:
    """It is refused while it can still be put right, before the notes close it."""
    (tmp_path / "2026-12-16.txt").write_text(text, encoding="utf-8")
    (tmp_path / "2026-12-16-notes.txt").write_text("Processed.", encoding="utf-8")
    storage = _MemoryStorage()

    with pytest.raises(ValueError, match="no sentences|unknown speaker"):
        push(storage, _lesson(Part.RAW), tmp_path)

    assert storage.saved == {}


def test_push_command_should_say_whether_the_lesson_is_still_waiting(
    tmp_path: Path,
) -> None:
    """Forgetting the notes is pointed out, since the lesson would come back."""
    folder = tmp_path / "2026-12-16"
    folder.mkdir()
    storage = _MemoryStorage(_lesson(Part.RAW))
    args = argparse.Namespace(folder=str(folder))

    assert "still waiting" in run_push(storage, args)

    (folder / "2026-12-16-notes.txt").write_text("Not a lesson.", encoding="utf-8")

    assert run_push(storage, args) == "Pushed: notes."


def test_push_command_should_refuse_a_folder_that_is_not_a_lesson(
    tmp_path: Path,
) -> None:
    """A mistyped folder is an error, not an empty success."""
    with pytest.raises(LookupError, match="no lesson in storage"):
        run_push(_MemoryStorage(), argparse.Namespace(folder=str(tmp_path)))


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


def test_push_should_save_the_notes_last(tmp_path: Path) -> None:
    """Notes mark a lesson as dealt with, so everything else is safe first."""
    lesson = _lesson(Part.RECORDING)
    _write_all(lesson, tmp_path)

    assert push(_MemoryStorage(), lesson, tmp_path)[-1] is Part.NOTES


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

    said = run_push(storage, argparse.Namespace(folder=str(folder)))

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
