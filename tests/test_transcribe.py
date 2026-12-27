"""Tests for turning transcribed words into a raw transcript."""

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path

import pytest

from scripts import transcribe as transcribe_module
from scripts.transcribe import run, transcribe, turns


@dataclass(frozen=True)
class _Word:
    text: str
    speaker_id: str | None


def _rendered(*words: _Word) -> list[str]:
    return [str(turn) for turn in turns(words)]


def test_turns_should_label_one_turn_per_change_of_speaker() -> None:
    """Consecutive words by one speaker join up, and a speaker keeps their label.

    Guards the ``SPEAKER S1:`` layout the lesson skills read, including a
    speaker returning after someone else has spoken.
    """
    assert _rendered(
        _Word("كيف", "speaker_1"),
        _Word(" ", "speaker_1"),
        _Word("الحال؟", "speaker_1"),
        _Word(" ", "speaker_1"),
        _Word("Fine.", "speaker_0"),
        _Word("جيد", "speaker_1"),
    ) == [
        "SPEAKER S1: كيف الحال؟",
        "SPEAKER S2: Fine.",
        "SPEAKER S1: جيد",
    ]


def test_turns_should_not_be_split_by_spacing() -> None:
    """Spacing credited to nobody, or to someone else, leaves a turn whole.

    Otherwise one speaker's sentence breaks into several turns, or an empty
    turn takes the S1 label from the first person to speak.
    """
    assert _rendered(
        _Word(" ", "speaker_1"),
        _Word("نعم", "speaker_0"),
        _Word(" ", None),
        _Word("صحيح", "speaker_0"),
    ) == ["SPEAKER S1: نعم صحيح"]


def test_turns_should_mark_unattributed_speech_as_unknown() -> None:
    """Speech with no speaker is S?, and takes no number from a real speaker.

    Numbering it would invent a person who was not in the lesson.
    """
    assert _rendered(_Word("آه", None), _Word("نعم", "speaker_0")) == [
        "SPEAKER S?: آه",
        "SPEAKER S1: نعم",
    ]


def test_run_should_send_nothing_when_the_transcript_exists(tmp_path: Path) -> None:
    """Without --force, an existing transcript is kept and nothing is sent.

    The recording does not exist here, so any attempt to send it would raise.
    Guards a repeated run against billing the same lesson each time.
    """
    output = tmp_path / "lesson.md"
    output.write_text("kept", encoding="utf-8")
    args = argparse.Namespace(
        recording=str(tmp_path / "lesson.mp4"), output=str(output), force=False
    )
    assert "Nothing sent" in run(args)
    assert output.read_text(encoding="utf-8") == "kept"


@pytest.mark.parametrize(
    ("name", "sent"),
    [("recording.mp4", "lesson.mp3"), ("recording.MP3", "recording.MP3")],
)
def test_transcribe_should_send_an_mp3(
    name: str, sent: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A video is converted first, beside the transcript; an MP3 goes as it is.

    A lesson's video is about forty times the size of its audio.
    """
    recording = tmp_path / "in" / name
    output = tmp_path / "out" / "lesson-raw.txt"
    converted: list[Path] = []
    billed: list[Path] = []

    def extract(_recording: Path, audio: Path) -> None:
        converted.append(audio)

    def send(_client: object, audio: Path) -> list[_Word]:
        billed.append(audio)
        return [_Word("نعم", "speaker_0")]

    monkeypatch.setattr(transcribe_module, "make_client", lambda: None)
    monkeypatch.setattr(transcribe_module, "extract_audio", extract)
    monkeypatch.setattr(transcribe_module, "transcribe_recording", send)

    assert transcribe(recording, output) == 1

    assert [audio.name for audio in billed] == [sent]
    assert converted == ([] if name.endswith("MP3") else [output.with_name(sent)])
    assert output.read_text(encoding="utf-8") == "SPEAKER S1: نعم\n"


def test_transcribe_should_not_say_it_is_sending_without_a_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A failure before ``Sending`` was free, and one after it may not have been.

    The daily task goes by that line to decide whether to try a lesson again.
    """

    def no_key() -> None:
        raise KeyError("ELEVENLABS_API_KEY")

    monkeypatch.setattr(transcribe_module, "make_client", no_key)

    with caplog.at_level(logging.INFO, "scripts"), pytest.raises(KeyError):
        transcribe(tmp_path / "lesson.mp3", tmp_path / "lesson-raw.txt")

    assert "Sending" not in caplog.text
