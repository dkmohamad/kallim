"""Tests for voicing a clean transcript: what is said, by whom, and what it costs.

A transcript that parses wrongly gives a track with a sentence missing or in the
wrong voice, and neither is visible until you listen to ten minutes of Arabic.
"""

import argparse
import datetime
from pathlib import Path
from typing import cast

import pytest
from pydub import AudioSegment
from pydub.utils import mediainfo

from scripts import script as script_module
from scripts.audio import Quota
from scripts.cache import AudioCache
from scripts.lesson import Lesson, LessonId, Part, Status
from scripts.model import PlayableAudio, Register, Speaker, Speech, Utterance
from scripts.script import Line, Script, run, stitch, synthesise

TRANSCRIPT = """الدَّرْسُ
The Lesson

التاريخ: 2026-12-16


الْمُقَدِّمَةُ
Introduction

المعلِّمة: مَرْحَبًا.
Hello.

كَيْفَ الْحَالُ؟
How are you?

ديفيد: أَنَا بِخَيْرٍ.
I'm well.


الْمَوْضُوعُ
The topic

ديفيد: تَضَايَقْتُ: شَعَرْتُ بِالضِّيقِ.
I got annoyed: I felt upset.


ملاحظات
Notes

The booking talk is left out.
"""


def _one_section(body: str) -> str:
    return f"الدَّرْسُ\nThe Lesson\n\n\nالْمُقَدِّمَةُ\nIntroduction\n\n{body}\n"


def _clip(milliseconds: int) -> PlayableAudio:
    return cast(PlayableAudio, AudioSegment.silent(duration=milliseconds))


def test_parse_should_give_each_sentence_to_whoever_is_speaking() -> None:
    """A turn's label is on its first sentence only, and holds until the next one.

    The title, headings, date and notes are to read, so none of them is voiced.
    """
    assert Script.parse(TRANSCRIPT).lines == [
        Line(Speaker.TEACHER, "مَرْحَبًا."),
        Line(Speaker.TEACHER, "كَيْفَ الْحَالُ؟"),
        Line(Speaker.DAVID, "أَنَا بِخَيْرٍ."),
        Line(Speaker.DAVID, "تَضَايَقْتُ: شَعَرْتُ بِالضِّيقِ."),
    ]


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("المعلِّمة: نَعَمْ.", "one line of English"),
        ("نَعَمْ.\nYes.", "no speaker"),
        ("حسن: نَعَمْ.\nYes.", "unknown speaker"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالمعلمة: نَعَمْ.\nYes.", "unknown speaker"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالْمُعَلِّمَةُ: نَعَمْ.\nYes.", "unknown speaker"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالمعلِّمة سارة: لَا.\nNo.", "unknown speaker"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالمعلِّمة:\nYes.", "no punctuation"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالْبَيْتُ\nThe house", "no punctuation"),
        ("ديفيد: نَعَمْ.\nYes.\n\n\nلَا.\nNo.", "this is a sentence"),
        ("ديفيد: نَعَمْ.\nYes.\n\n\nالْبَيْتُ\nThe house", "no sentences under"),
        ("ديفيد: نَعَمْ.\nلَا.", "one line of English"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالمعلِّمة لَا.\nNo.", "expected a colon"),
        ("ديفيد: نَعَمْ.\nYes.\n\nالمعلِّمة؛ لَا.\nNo.", "expected a colon"),
        ("ديفيد: المعلِّمة: لَا.\nNo.", "expected a colon"),
        ("ديفيد: نَعَمْ.\nYes.\n\n- المعلِّمة: لَا.\nNo.", "unknown speaker"),
        ("ديفيد: نَعَمْ.\nYes.\n\n**المعلِّمة**: لَا.\nNo.", "unknown speaker"),
        ("ديفيد: نَعَمْ.\nYes.\n\n \n\nلَا.\nNo.", "blank line"),
        ("ديفيد: أَنَا (هُنَا).\nI'm here.", "brackets"),
        ("ديفيد: عِنْدِي 3 كُتُبٍ.\nI have three books.", "digits, English"),
        ("ديفيد: Yes.\nنَعَمْ.", "one line of English"),
        ("", "no sentences"),
    ],
)
def test_parse_should_refuse_what_would_be_voiced_wrongly(
    body: str, reason: str
) -> None:
    """A malformed transcript stops before anything is paid for.

    A mistyped label would be read aloud by the last speaker, followed by the other
    person's line.
    """
    with pytest.raises(ValueError, match=reason):
        Script.parse(_one_section(body))


def test_parse_should_refuse_a_first_section_joined_to_the_title() -> None:
    """One blank line too few would lose the whole section without a word."""
    joined = TRANSCRIPT.replace("2026-12-16\n\n\n", "2026-12-16\n\n")

    with pytest.raises(ValueError, match="two blank lines"):
        Script.parse(joined)


def test_parse_should_refuse_a_sentence_joined_to_its_heading() -> None:
    """The heading isn't voiced, so a sentence joined to it would go unsaid."""
    joined = TRANSCRIPT.replace("Introduction\n\n", "Introduction\n")

    with pytest.raises(ValueError, match="one line of English"):
        Script.parse(joined)


def test_parse_should_read_a_label_whatever_its_spacing() -> None:
    """A space or a direction mark never puts a line in the other person's voice."""
    body = "ديفيد : نَعَمْ.\nYes.\n\n\u200fالمعلِّمة:لَا.\nNo."

    assert Script.parse(_one_section(body)).lines == [
        Line(Speaker.DAVID, "نَعَمْ."),
        Line(Speaker.TEACHER, "لَا."),
    ]


def test_parse_should_not_take_a_dash_before_a_colon_for_a_label() -> None:
    """A valid sentence is never refused for its punctuation."""
    said = "نَعَمْ - هُوَ: لَا."

    [line] = Script.parse(_one_section(f"ديفيد: {said}\nYes - he is: no.")).lines

    assert line == Line(Speaker.DAVID, said)


def test_the_same_sentence_should_cache_separately_per_speaker() -> None:
    """Two speakers saying one sentence get two clips, not one shared clip.

    If the voice were dropped from the key, whichever speaker was synthesised
    first would silently supply the other's audio.
    """
    said = "نَعَمْ"
    assert Line(Speaker.TEACHER, said).key != Line(Speaker.DAVID, said).key


def test_a_line_and_an_utterance_should_have_different_keys() -> None:
    """A transcript line never collides with a bank chunk over the same Arabic."""
    said = "نَعَمْ"
    assert Line(Speaker.DAVID, said).key != Utterance(said, Register.MSA).key


def test_a_repeated_sentence_should_be_paid_for_once(tmp_path: Path) -> None:
    """Short answers recur through a lesson, and each is billed only once.

    The dry run has to count them the same way, or it overstates the cost.
    """
    script = Script.parse(_one_section("ديفيد: نَعَمْ.\nYes.\n\nلَا.\nNo.\n\nنَعَمْ.\nYes."))
    cache = AudioCache(tmp_path)
    said: list[str] = []

    def synth(speech: Speech) -> PlayableAudio:
        said.append(speech.spoken)
        return _clip(100)

    due = [line.spoken for line in script.due(cache, force=False)]
    synthesise(script.lines, synth, cache, force=True)

    assert due == said == ["نَعَمْ.", "لَا."]


def test_stitch_should_leave_a_longer_gap_between_sections() -> None:
    """A new section is heard as one, and the track doesn't end on silence."""
    script = Script.parse(TRANSCRIPT)
    clips = {line.key: _clip(1000) for line in script.lines}

    track = cast("AudioSegment", stitch(script, clips))

    assert len(track) == 4 * 1000 + 2 * 700 + 1600


@pytest.fixture
def transcript(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clean transcript on disk, with ElevenLabs replaced by silence."""
    monkeypatch.setattr(script_module, "SCRIPT_AUDIO_DIR", tmp_path / "cache")
    monkeypatch.setattr(script_module, "load_dotenv", lambda: None)
    monkeypatch.setattr(script_module, "get_quota", lambda: None)
    monkeypatch.setattr(script_module, "make_client", lambda: None)
    monkeypatch.setattr(script_module, "voice_map", lambda _voices: {})
    monkeypatch.setattr(
        script_module, "ElevenLabsSynthesiser", lambda *_: lambda _speech: _clip(100)
    )
    path = tmp_path / "2026-12-16.txt"
    path.write_text(TRANSCRIPT, encoding="utf-8")
    return path


def _args(transcript: Path, *, render: bool) -> argparse.Namespace:
    return argparse.Namespace(transcript=str(transcript), render=render, force=False)


def test_run_should_write_the_mp3_where_push_looks_for_it(transcript: Path) -> None:
    """The two agree on the name, and nothing is made without ``--render``.

    In storage every lesson's MP3 has the same name, so its title says which it is.
    """
    lesson = Lesson(
        LessonId("lesson"), datetime.date(2026, 12, 16), frozenset(), Status.WAITING
    )
    mp3 = lesson.path(Part.CONVERSATION, transcript.parent)

    run(_args(transcript, render=False))
    assert not mp3.exists()

    run(_args(transcript, render=True))
    assert mediainfo(str(mp3))["TAG"]["title"] == "2026-12-16 الدَّرْسُ"


def test_run_should_not_start_what_the_quota_cannot_finish(
    transcript: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Running out part-way would pay for clips and leave no MP3."""
    monkeypatch.setattr(script_module, "get_quota", lambda: Quota(99, 100, "free"))

    with pytest.raises(ValueError, match="not enough credits"):
        run(_args(transcript, render=True))

    assert not (transcript.parent / "cache").exists()
