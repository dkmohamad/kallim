"""Tests for ``kallim compose``: chunks written out as texts to speak."""

import argparse
from pathlib import Path

import pytest

from kallim import compose as compose_module
from kallim.chunks import Chunks
from kallim.compose import compose, run
from kallim.config import BANK_CSVS
from kallim.model import Chunk, Register, Utterance
from kallim.transcript import Line, Transcript


def _chunk(english: str, arabic: str, register: Register = Register.MSA) -> Chunk:
    return Chunk(
        "a1",
        Utterance(english, Register.ENGLISH),
        Utterance(arabic, register),
        "greetings",
    )


def test_compose_should_give_time_to_speak_after_each_line() -> None:
    """English, silence, Arabic, silence, with a dialect in its own voice."""
    text = compose(
        [_chunk("Hello (lit. welcome)", "مَرْحَبًا"), _chunk("Hi", "هَلَا", Register.IRAQI)]
    )
    assert Transcript.parse(text).lines == [
        Line(Register.ENGLISH, "Hello", 0),
        Line(Register.MSA, "مَرْحَبًا", 3),
        Line(Register.ENGLISH, "Hi", 3),
        Line(Register.IRAQI, "هَلَا", 3),
    ]


@pytest.mark.parametrize("bank", BANK_CSVS, ids=lambda path: path.stem)
def test_compose_should_reuse_every_clip_a_bank_has(bank: Path) -> None:
    """Every line of the text is a bank clip, so speaking it is not paid for.

    Checked on the real banks, where a gloss can start with an Arabic word.
    """
    chunks = Chunks.load(bank)
    lines = Transcript.parse(compose(chunks)).lines
    assert [line.key for line in lines] == [
        utterance.key for chunk in chunks for utterance in chunk.utterances
    ]


def test_compose_should_label_what_would_be_misread_or_refuse_it() -> None:
    """A chunk is never given another voice, or fewer words, without saying so."""
    lines = Transcript.parse(compose([_chunk("Iraqi: hello", "نَعَمْ")])).lines
    assert lines[0] == Line(Register.ENGLISH, "Iraqi: hello")
    with pytest.raises(ValueError, match="WiFi"):
        compose([_chunk("Fast wifi", "WiFi سَرِيع")])
    with pytest.raises(ValueError, match="no voice for"):
        compose(
            [_chunk("He said: yes", "قال: نعم"), _chunk("Hi", "هَلَا", Register.IRAQI)]
        )


def test_compose_should_keep_a_number_in_its_own_voice() -> None:
    """Without a label it would be said like the line before it."""
    chunks = [_chunk("1945", "١٩٤٥"), _chunk("1946", "١٩٤٦")]
    voices = [line.voice for line in Transcript.parse(compose(chunks)).lines]
    assert voices == [Register.ENGLISH, Register.MSA] * 2


def _args(bank: Path, collection: Path, **which: object) -> argparse.Namespace:
    chosen = {"topic": None, "anki": False, **which}
    return argparse.Namespace(
        input=str(bank), collection=str(collection), max_ivl=21, **chosen
    )


@pytest.fixture
def bank(tmp_path: Path, anki_bank: Chunks, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The Anki tests' bank as a file, with somewhere to write the texts."""
    monkeypatch.setattr(compose_module, "make_run_dir", lambda: tmp_path)
    path = tmp_path / "bank.csv"
    rows = [",".join(chunk.to_row()) for chunk in anki_bank]
    header = "id,arabic,english,register,topic,priority"
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def test_run_should_write_what_is_being_learned(
    tmp_path: Path, bank: Path, anki_collection: Path
) -> None:
    """The Anki track is always the same file name, so it can be replaced in Drive."""
    run(_args(bank, anki_collection, anki=True))
    text = (tmp_path / "learning.txt").read_text(encoding="utf-8")
    english = [ln.text for ln in Transcript.parse(text).lines if ln.voice == "english"]
    assert english == ["learning", "young", "relearning"]


def test_run_should_refuse_an_empty_selection(
    tmp_path: Path, anki_bank: Chunks, anki_collection: Path, bank: Path
) -> None:
    """Nothing being learned usually means desktop Anki hasn't synced."""
    header = "id,arabic,english,register,topic,priority"
    unseen = [",".join(c.to_row()) for c in anki_bank if c.id == "new"]
    bank.write_text("\n".join([header, *unseen]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sync desktop Anki first"):
        run(_args(bank, anki_collection, anki=True))
    with pytest.raises(ValueError, match="not found"):
        run(_args(bank, anki_collection, topic="dining"))


def test_run_should_write_a_text_for_each_topic(
    tmp_path: Path, bank: Path, anki_collection: Path, anki_bank: Chunks
) -> None:
    """With no topic named, every one is written, and none is left out."""
    run(_args(bank, anki_collection))
    names = {path.stem for path in tmp_path.glob("*.txt")}
    assert names == {chunk.topic for chunk in anki_bank}


def test_run_should_write_nothing_if_one_topic_is_refused(
    tmp_path: Path, bank: Path, anki_collection: Path
) -> None:
    """Some topics' texts without the others would look like the whole library."""
    with bank.open("a", encoding="utf-8") as rows:
        rows.write("w1,WiFi سَرِيع,Fast wifi,msa,shopping,normal\n")
    with pytest.raises(ValueError, match="WiFi"):
        run(_args(bank, anki_collection))
    assert not list(tmp_path.glob("*.txt"))
