"""Tests for reading a text: which voice says each line, and the silence before it.

A line in the wrong voice, or one that is missing, isn't noticed until someone
listens to the track, and by then it has been paid for.
"""

import pytest

from kallim.model import Register, Speaker, Utterance
from kallim.transcript import Line, Transcript

LESSON = """فِي السُّوقِ
At the market

المعلِّمة: أَيْنَ ذَهَبْتَ أَمْسِ؟
Where did you go yesterday?

وَمَاذَا اشْتَرَيْتَ؟
And what did you buy?

ديفيد: قُلْتُ لَهَا: ذَهَبْتُ إِلَى السُّوقِ.
I told her: I went to the market.


فِي الْبَيْتِ
At home
"""


def test_parse_should_say_every_line_in_the_voice_the_text_gives_it() -> None:
    """Headings, English and both speakers are all said, in the order written.

    A turn runs on past its English and one blank line. Two end it, so the second
    heading isn't in David's voice.
    """
    assert Transcript.parse(LESSON).lines == [
        Line(Register.MSA, "فِي السُّوقِ", 0),
        Line(Register.ENGLISH, "At the market", 0),
        Line(Speaker.TEACHER, "أَيْنَ ذَهَبْتَ أَمْسِ؟", 1),
        Line(Register.ENGLISH, "Where did you go yesterday?", 0),
        Line(Speaker.TEACHER, "وَمَاذَا اشْتَرَيْتَ؟", 1),
        Line(Register.ENGLISH, "And what did you buy?", 0),
        Line(Speaker.DAVID, "قُلْتُ لَهَا: ذَهَبْتُ إِلَى السُّوقِ.", 1),
        Line(Register.ENGLISH, "I told her: I went to the market.", 0),
        Line(Register.MSA, "فِي الْبَيْتِ", 2),
        Line(Register.ENGLISH, "At home", 0),
    ]


@pytest.mark.parametrize(
    ("text", "voice", "said"),
    [
        ("ذهبت إلى السوق", Register.MSA, "ذهبت إلى السوق"),
        ("قال: نعم", Register.MSA, "قال: نعم"),
        ("«نَعَمْ»", Register.MSA, "«نَعَمْ»"),
        ("٣ كُتُبٍ", Register.MSA, "٣ كُتُبٍ"),
        ("3 books", Register.ENGLISH, "3 books"),
        ("“ẓallat” means stayed", Register.ENGLISH, "“ẓallat” means stayed"),
        ("ʿAjība?", Register.ENGLISH, "ʿAjība?"),
        ("Iraqi: شْلُونَك", Register.IRAQI, "شْلُونَك"),
        ("iraqi: شْلُونَك", Register.IRAQI, "شْلُونَك"),
        ("المعلمة: نَعَمْ", Speaker.TEACHER, "نَعَمْ"),
        ("المُعَلِّمَة: نَعَمْ", Speaker.TEACHER, "نَعَمْ"),
        ("ديفيد: ١٩٤٥", Speaker.DAVID, "١٩٤٥"),
        ("MSA: نَعَمْ", Register.MSA, "نَعَمْ"),
        ("Iraqi\u200f: \u2067نَعَمْ\u2069", Register.IRAQI, "نَعَمْ"),
        ("ديفيد:\u200f نَعَمْ.", Speaker.DAVID, "نَعَمْ."),
        ("Egyptian: عَامِل إِيه", Register.EGYPTIAN, "عَامِل إِيه"),
        ("English: لَدَيْنَا means we have", Register.ENGLISH, "لَدَيْنَا means we have"),
        ("ديفيد: Okay.", Register.ENGLISH, "Okay."),
        ("\ufeffديفيد: نَعَمْ.", Speaker.DAVID, "نَعَمْ."),
        ("\u200fنَعَمْ.", Register.MSA, "نَعَمْ."),
    ],
)
def test_parse_should_read_a_plain_line(
    text: str, voice: Register | Speaker, said: str
) -> None:
    """A text needs no title, label, vowels or punctuation to be read."""
    assert Transcript.parse(text).lines == [Line(voice, said)]


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("حسن: لَا.", "no voice for 'حسن'"),
        ("irqi: لَا.", "no voice for"),
        ("Teacher: لَا.", "no voice for"),
        ("المعلِّمة سارة: لَا.", "no voice for"),
        ("التاريخ: 2026-12-16", "no voice for"),
        ("المعلِّمة لَا.", "expected a colon"),
        ("المعلمة لَا.", "expected a colon"),
        ("ديفيد\u200f لَا.", "expected a colon"),
        ("المُعَلِّمَة لَا.", "expected a colon"),
        ("المعلِّمة:", "nothing to say"),
    ],
)
def test_parse_should_refuse_a_mistyped_label_among_good_ones(
    line: str, reason: str
) -> None:
    """It would be read aloud, in the last speaker's voice."""
    with pytest.raises(ValueError, match=reason):
        Transcript.parse(f"ديفيد: نَعَمْ.\n\n{line}")


@pytest.mark.parametrize(
    ("text", "voices"),
    [
        ("ديفيد: لَا\nEnglish: hi\nنَعَمْ", [Speaker.DAVID, "english", Speaker.DAVID]),
        ("It ended in\n1945\nنَعَمْ", ["english", "english", "msa"]),
        ("Iraqi: زين\n1945", ["iraqi", "iraqi"]),
    ],
)
def test_parse_should_not_let_one_language_into_the_others_voice(
    text: str, voices: list[str]
) -> None:
    """An English label is for one line, and a number is said like what it follows."""
    assert [line.voice for line in Transcript.parse(text).lines] == voices


@pytest.mark.parametrize(
    "said", ["المُعَلِّمَةُ هُنَا.", "المُعَلِّمَةُ، هُنَا.", "المُعَلِّمَةُ.", "ديفيد، كَيْفَ حَالُكَ؟"]
)
def test_parse_should_read_a_sentence_that_starts_with_a_name(said: str) -> None:
    """A case ending or punctuation makes it part of the sentence, not a label."""
    lines = Transcript.parse(f"ديفيد: نَعَمْ.\n\n{said}").lines
    assert lines[1] == Line(Speaker.DAVID, said, 1)


@pytest.mark.parametrize("text", ["", "\n \n", "---\n…"])
def test_parse_should_refuse_a_text_with_nothing_to_say(text: str) -> None:
    """An empty MP3 would look like a finished one."""
    with pytest.raises(ValueError, match="nothing to say"):
        Transcript.parse(text)


@pytest.mark.parametrize(
    ("line", "key"),
    [
        (Line(Speaker.TEACHER, "نَعَمْ."), "484cb38ca71f9cc9"),
        (Line(Speaker.DAVID, "نَعَمْ."), "17c8deafd84e8f9a"),
        (Line(Register.MSA, "نَعَمْ."), "9c8a00efe06aa201"),
        (Line(Register.ENGLISH, "Yes."), "96d8061ff213a2e1"),
    ],
)
def test_key_should_never_change(line: Line, key: str) -> None:
    """The key is the name of a clip that has been paid for.

    If one of these fails, every clip already made would be bought again.
    """
    assert line.key == key


def test_key_should_be_the_same_as_the_banks_and_ignore_the_silence() -> None:
    """A line that is also a chunk uses the chunk's clip."""
    chunk = Utterance("نَعَمْ.", Register.MSA)
    assert Line(Register.MSA, "نَعَمْ.", blanks=3).key == chunk.key
