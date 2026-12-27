"""Tests for taking a lesson from its recording to a raw transcript."""

import argparse
import datetime
from pathlib import Path

import pytest

from scripts import lesson as lesson_module
from scripts.lesson import Lesson, LessonId, Part, prepare, run_finish, run_prepare
from scripts.model import DamagedError

_RAW_TEXT = "SPEAKER S1: نعم"


def _lesson(*parts: Part, date: str = "2026-12-16") -> Lesson:
    return Lesson(LessonId(date), datetime.date.fromisoformat(date), frozenset(parts))


class _MemoryStorage:
    """A LessonStorage in memory, which can be told to refuse some parts."""

    def __init__(self, *lessons: Lesson, refuses: frozenset[Part] = frozenset()):
        self._lessons = lessons
        self.refuses = refuses
        self.loaded: list[Part] = []
        self.saved: dict[Part, str] = {}

    def lessons(self) -> list[Lesson]:
        return list(self._lessons)

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        self.loaded.append(part)
        path.write_text(f"{part} of {lesson_id}", encoding="utf-8")

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        if part in self.refuses:
            raise OSError(f"can't save {part} of {lesson_id}")
        self.saved[part] = path.read_text(encoding="utf-8")


@pytest.fixture
def billed(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Stands in for ffmpeg and ElevenLabs; lists each recording billed."""
    calls: list[Path] = []

    def extract(_recording: Path, output: Path) -> None:
        output.write_text("mp3", encoding="utf-8")

    def transcribe(recording: Path, output: Path) -> int:
        calls.append(recording)
        output.write_text(_RAW_TEXT, encoding="utf-8")
        return 1

    monkeypatch.setattr(lesson_module, "extract_audio", extract)
    monkeypatch.setattr(lesson_module, "transcribe", transcribe)
    return calls


def test_lesson_should_be_due_until_it_has_a_transcript_or_a_problem() -> None:
    """A lesson is picked up once recorded, and dropped once dealt with.

    A stopped lesson must not run again each day, because transcribing costs
    money. One that got part-way is still due, even if its
    recording has since been deleted.
    """
    assert _lesson(Part.RECORDING).is_due
    assert _lesson(Part.RECORDING, Part.AUDIO).is_due
    assert _lesson(Part.RAW).is_due
    assert not _lesson(Part.RECORDING, Part.TRANSCRIPT).is_due
    assert not _lesson(Part.RECORDING, Part.PROBLEM).is_due
    assert not _lesson().is_due


def test_prepare_should_save_the_audio_and_the_raw_transcript(
    tmp_path: Path, billed: list[Path]
) -> None:
    """A new lesson is transcribed once, and both results are saved."""
    storage = _MemoryStorage()

    raw = prepare(storage, _lesson(Part.RECORDING), tmp_path)

    assert storage.saved == {Part.AUDIO: "mp3", Part.RAW: _RAW_TEXT}
    assert raw.read_text(encoding="utf-8") == _RAW_TEXT
    assert len(billed) == 1


def test_prepare_should_never_pay_for_a_lesson_twice(
    tmp_path: Path, billed: list[Path]
) -> None:
    """A raw transcript already saved is loaded, not made again.

    This is what lets a lesson whose cleaning failed be picked up the next day.
    """
    storage = _MemoryStorage()

    prepare(storage, _lesson(Part.RECORDING, Part.AUDIO, Part.RAW), tmp_path)

    assert storage.loaded == [Part.RAW]
    assert billed == []


def test_prepare_should_not_pay_again_after_a_failed_save(
    tmp_path: Path, billed: list[Path]
) -> None:
    """A transcript that couldn't be saved is saved from disk next time."""
    storage = _MemoryStorage(refuses=frozenset({Part.RAW, Part.PROBLEM}))
    lesson = _lesson(Part.RECORDING, Part.AUDIO)
    with pytest.raises(OSError):
        prepare(storage, lesson, tmp_path)
    storage.refuses = frozenset()

    prepare(storage, lesson, tmp_path)

    assert storage.saved == {Part.RAW: _RAW_TEXT}
    assert len(billed) == 1


def test_prepare_should_leave_a_problem_note_when_a_paid_step_fails(
    tmp_path: Path, billed: list[Path]
) -> None:
    """A failure once money is spent is explained in a note, and fails the run.

    The note is what stops the lesson being tried, and paid for, every day.
    """
    storage = _MemoryStorage(refuses=frozenset({Part.RAW}))

    with pytest.raises(OSError):
        prepare(storage, _lesson(Part.RECORDING), tmp_path)

    assert "can't save raw" in storage.saved[Part.PROBLEM]
    assert len(billed) == 1


@pytest.mark.parametrize(
    ("step", "error"),
    [
        ("extract_audio", DamagedError("half a video")),
        ("transcribe", TimeoutError("no reply")),
    ],
)
def test_prepare_should_set_a_lesson_aside_when_a_step_fails(
    step: str,
    error: Exception,
    tmp_path: Path,
    billed: list[Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A damaged recording, or a call that may have been billed, gets a note."""

    def fail(*_: Path) -> None:
        raise error

    monkeypatch.setattr(lesson_module, step, fail)
    storage = _MemoryStorage()

    with pytest.raises(type(error)):
        prepare(storage, _lesson(Part.RECORDING), tmp_path)

    assert str(error) in storage.saved[Part.PROBLEM]
    assert Part.RAW not in storage.saved
    assert billed == []


def test_prepare_should_set_a_lesson_aside_when_its_mp3_arrives_damaged(
    tmp_path: Path, billed: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The damaged MP3 stays in storage, so the next run would pay for it."""
    storage = _MemoryStorage()
    save = storage.save

    def damage(lesson_id: LessonId, part: Part, path: Path) -> None:
        if part is Part.AUDIO:
            raise DamagedError("arrived damaged")
        save(lesson_id, part, path)

    monkeypatch.setattr(storage, "save", damage)

    with pytest.raises(DamagedError):
        prepare(storage, _lesson(Part.RECORDING), tmp_path)

    assert "arrived damaged" in storage.saved[Part.PROBLEM]
    assert billed == []


def test_prepare_should_not_blame_the_lesson_for_a_missing_ffmpeg(
    tmp_path: Path, billed: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A broken machine leaves the lesson due, or one would be lost each day."""

    def fail(*_: Path) -> None:
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(lesson_module, "extract_audio", fail)
    storage = _MemoryStorage()

    with pytest.raises(FileNotFoundError):
        prepare(storage, _lesson(Part.RECORDING), tmp_path)

    assert storage.saved == {}
    assert billed == []


def test_prepare_should_not_set_a_lesson_aside_over_a_storage_fault(
    tmp_path: Path, billed: list[Path]
) -> None:
    """A fault before anything is paid for leaves the lesson due for next time."""
    storage = _MemoryStorage(refuses=frozenset({Part.AUDIO}))

    with pytest.raises(OSError):
        prepare(storage, _lesson(Part.RECORDING), tmp_path)

    assert storage.saved == {}
    assert billed == []


def test_prepare_command_should_take_the_oldest_lesson(
    tmp_path: Path, billed: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lessons are processed in date order, one at a time, skipping finished ones."""
    monkeypatch.setattr(lesson_module, "TRANSCRIPTS_DIR", tmp_path)
    storage = _MemoryStorage(
        _lesson(Part.RECORDING, date="2026-12-20"),
        _lesson(Part.RECORDING, date="2026-12-16"),
        _lesson(Part.RECORDING, Part.TRANSCRIPT, date="2026-12-09"),
    )

    report = run_prepare(storage, argparse.Namespace())

    assert "lesson finish 2026-12-16 " in report
    assert "Still waiting: 1" in report
    assert len(billed) == 1


def test_prepare_command_should_say_when_nothing_is_due() -> None:
    """The daily task reads this to know that it can stop."""
    assert run_prepare(_MemoryStorage(), argparse.Namespace()) == "Nothing due."


@pytest.mark.parametrize(
    ("text", "reason"), [("", "is empty"), ("SPEAKER S1: نعم", "speaker labels")]
)
def test_finish_command_should_refuse_what_is_not_a_clean_transcript(
    text: str, reason: str, tmp_path: Path
) -> None:
    """An empty or raw file never closes a lesson, since nothing reopens it."""
    path = tmp_path / "clean.txt"
    path.write_text(text, encoding="utf-8")
    storage = _MemoryStorage()

    with pytest.raises(ValueError, match=reason):
        run_finish(storage, argparse.Namespace(lesson="a", transcript=str(path)))

    assert storage.saved == {}
