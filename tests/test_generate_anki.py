"""Tests for the ``kallim anki`` command."""

import argparse
from pathlib import Path

import pytest

from kallim import generate_anki
from kallim.chunks import Chunks


def test_anki_should_not_pay_for_a_chunk_that_speak_has_voiced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With every clip in the other text's folder, a dry run has nothing to make."""
    bank = tmp_path / "bank.csv"
    bank.write_text(
        "id,arabic,english,register,topic,priority\na1,نَعَمْ,Yes,msa,greetings,normal\n",
        encoding="utf-8",
    )
    for key in Chunks.load(bank).audio_keys():
        (tmp_path / f"{key}.mp3").touch()
    monkeypatch.setattr(generate_anki, "load_dotenv", lambda: None)
    monkeypatch.setattr(generate_anki, "get_quota", lambda: None)
    monkeypatch.setattr(generate_anki, "AUDIO_DIR", tmp_path / "empty")
    monkeypatch.setattr(generate_anki, "SCRIPT_AUDIO_DIR", tmp_path)
    args = argparse.Namespace(
        input=str(bank), section=None, dry_run=True, no_audio=False, force=False
    )
    assert "≈ 0 credits" in (generate_anki.run(args) or "")
