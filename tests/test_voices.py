"""Tests for the ElevenLabs voices and client."""

import pytest

from kallim.audio import make_client
from kallim.config import VOICE_IDS
from kallim.model import Register, Speaker


def test_every_register_and_speaker_should_have_a_voice() -> None:
    """One without would stop a run part-way, after the lines before it are paid for."""
    assert set(VOICE_IDS) == {*Register, *Speaker}
    assert all(VOICE_IDS.values())


def test_client_should_not_get_a_key_with_a_stray_newline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The key is stripped, because the client's error for a bad one quotes it."""
    keys: list[str] = []

    def record(*, api_key: str) -> None:
        keys.append(api_key)

    monkeypatch.setenv("ELEVENLABS_API_KEY", "key\n")
    monkeypatch.setattr("elevenlabs.client.ElevenLabs", record)

    make_client()

    assert keys == ["key"]
