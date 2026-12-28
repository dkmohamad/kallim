"""Tests for ``kallim speak``: what is paid for, and what the track holds."""

import argparse
from pathlib import Path
from typing import cast

import pytest
from pydub import AudioSegment

from kallim import speak
from kallim.audio import Quota
from kallim.cache import AudioCache
from kallim.model import (
    ContentBlockedError,
    PlayableAudio,
    Register,
    Speech,
    Utterance,
)
from kallim.speak import due, stitch, synthesise
from kallim.transcript import Line, Transcript


class _Voice:
    """Stands in for ElevenLabs, and remembers what it was asked to say."""

    def __init__(self) -> None:
        self.said: list[str] = []

    def __call__(self, speech: Speech) -> PlayableAudio:
        self.said.append(speech.spoken)
        return _clip(100)


def _clip(milliseconds: int) -> PlayableAudio:
    return cast(PlayableAudio, AudioSegment.silent(duration=milliseconds))


@pytest.fixture
def voice(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Voice:
    """A run with empty clip folders, plenty of credits and no network."""
    made = _Voice()

    def synthesiser(_client: object, _voices: dict[str, str]) -> _Voice:
        return made

    for name, folder in (("SCRIPT_AUDIO_DIR", "scripts"), ("AUDIO_DIR", "bank")):
        monkeypatch.setattr(speak, name, tmp_path / folder)
    monkeypatch.setattr(speak, "load_dotenv", lambda: None)
    monkeypatch.setattr(speak, "get_quota", lambda: Quota(0, 1000, "test"))
    monkeypatch.setattr(speak, "make_client", lambda: None)
    monkeypatch.setattr(speak, "ElevenLabsSynthesiser", synthesiser)
    for name in ("MSA", "ENGLISH"):
        monkeypatch.setenv(f"ELEVENLABS_VOICE_{name}", "id")
    for name in ("IRAQI", "EGYPTIAN", "TEACHER", "DAVID"):
        monkeypatch.delenv(f"ELEVENLABS_VOICE_{name}", raising=False)
    return made


def _args(path: Path, *, render: bool, force: bool = False) -> argparse.Namespace:
    return argparse.Namespace(text=str(path), render=render, force=force)


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "2026-12-16.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_run_should_say_only_what_is_missing_and_say_it_once(
    voice: _Voice, tmp_path: Path
) -> None:
    """A repeated line, a bank chunk's line and a second run are not paid for."""
    text = _write(tmp_path, "نَعَمْ.\nYes.\n\nلَا.\nNo.\n\nنَعَمْ.\nYes.\n")
    AudioCache(tmp_path / "bank")[Utterance("No.", Register.ENGLISH).key] = _clip(100)

    dry = speak.run(_args(text, render=False))
    assert "3 clips" in dry
    assert f"{len('نَعَمْ.Yes.لَا.')} credits" in dry
    assert voice.said == []

    speak.run(_args(text, render=True))
    assert voice.said == ["نَعَمْ.", "Yes.", "لَا."]
    assert "0 clips" in speak.run(_args(text, render=True))
    assert len(voice.said) == 3


def test_run_should_pay_once_for_a_repeat_when_forced(
    voice: _Voice, tmp_path: Path
) -> None:
    """The cost a dry run shows is the cost of the render, forced or not."""
    text = _write(tmp_path, "نَعَمْ.\n\nنَعَمْ.\n")
    speak.run(_args(text, render=True))
    assert "1 clips" in speak.run(_args(text, render=False, force=True))
    speak.run(_args(text, render=True, force=True))
    assert voice.said == ["نَعَمْ.", "نَعَمْ."]


def test_run_should_never_write_over_a_lessons_recording(
    voice: _Voice, tmp_path: Path
) -> None:
    """A lesson's recording is <date>.mp3, beside its transcript <date>.txt."""
    text = _write(tmp_path, "نَعَمْ.")
    recording = text.with_suffix(".mp3")
    recording.write_bytes(b"the lesson")
    speak.run(_args(text, render=True))
    assert recording.read_bytes() == b"the lesson"
    assert (tmp_path / "2026-12-16-spoken.mp3").exists()


def test_run_should_need_no_credits_for_clips_it_has(
    voice: _Voice, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An account over its limit can still have what it has paid for."""
    text = _write(tmp_path, "نَعَمْ.")
    speak.run(_args(text, render=True))
    monkeypatch.setattr(speak, "get_quota", lambda: Quota(1500, 1000, "test"))
    assert "Written" in speak.run(_args(text, render=True))


def test_run_should_refuse_a_line_too_long_to_say(
    voice: _Voice, tmp_path: Path
) -> None:
    """The service would refuse it only after the lines before it were paid for."""
    text = _write(tmp_path, "نَعَمْ.\n" + "لَا " * 5000)
    with pytest.raises(ValueError, match="break it up"):
        speak.run(_args(text, render=True))
    assert voice.said == []


def test_run_should_spend_nothing_it_cannot_finish(
    voice: _Voice, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Too few credits, or a voice that isn't set, stops before the first clip."""
    text = _write(tmp_path, "نَعَمْ.\n\nIraqi: إِي\n")
    with pytest.raises(ValueError, match="ELEVENLABS_VOICE_IRAQI"):
        speak.run(_args(text, render=True))
    monkeypatch.setattr(speak, "get_quota", lambda: Quota(999, 1000, "test"))
    with pytest.raises(ValueError, match="not enough credits"):
        speak.run(_args(text, render=True))
    assert voice.said == []


def test_synthesise_should_stop_at_a_line_that_is_refused(tmp_path: Path) -> None:
    """A track without it would no longer be the text."""

    def refuse(speech: Speech) -> PlayableAudio:
        raise ContentBlockedError(speech.spoken)

    clips = AudioCache(tmp_path)
    lines = Transcript.parse("نَعَمْ.").lines
    with pytest.raises(ValueError, match="refuses to say 'نَعَمْ"):
        synthesise(due(lines, clips, force=False), refuse, clips)


def test_stitch_should_leave_the_silence_the_text_has(tmp_path: Path) -> None:
    """0.8 seconds for each blank line, the same for none, and none at the ends."""
    lines = [
        Line(Register.MSA, "أ", blanks=2),
        Line(Register.MSA, "ب", blanks=0),
        Line(Register.MSA, "ج", blanks=1),
        Line(Register.MSA, "د", blanks=3),
    ]
    clips = AudioCache(tmp_path)
    for line in lines:
        clips[line.key] = _clip(100)
    clip = len(cast(AudioSegment, clips[lines[0].key]))
    track = cast(AudioSegment, stitch(lines, clips))
    assert len(track) == 4 * clip + 800 + 800 + 2400
