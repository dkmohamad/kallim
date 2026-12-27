"""The ElevenLabs adapters, and playable-clip composition.

``ElevenLabsSynthesiser`` turns a line of ``Speech`` into playable audio
(generation only, no I/O) and is the callable adapter for the model's
``Synthesiser`` port; ``make_synthesiser`` builds it and returns it for the
caller to inject (e.g. into ``ensure_cached``). ``transcribe_recording`` goes
the other way, from a recording to its words. ``stitch`` concatenates clips for
the shadowing layout. (The audio cache and the mp3 codec live in
``scripts.cache`` with the other persistence.)

This module imports pydub/elevenlabs *lazily* (inside the functions that use
them) so commands that don't make audio — lint, prune, --help — don't pay to
load them. PLC0415 is waived here in pyproject for exactly this.
"""

from __future__ import annotations

import io
import logging
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, cast

from .config import (
    STT_LANGUAGE,
    STT_MAX_SPEAKERS,
    STT_MODEL_ID,
    STT_SECONDARY_LANGUAGES,
    STT_TIMEOUT_SECONDS,
    TTS_MODEL_ID,
)
from .model import (
    ContentBlockedError,
    PlayableAudio,
    Register,
    Speech,
    SpokenWord,
    Synthesiser,
)

if TYPE_CHECKING:
    from elevenlabs.client import ElevenLabs
    from pydub import AudioSegment

__all__ = [
    "ElevenLabsSynthesiser",
    "Quota",
    "get_quota",
    "list_voices",
    "make_client",
    "make_synthesiser",
    "stitch",
    "transcribe_recording",
    "voice_map",
]

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Quota:
    """An ElevenLabs subscription's character (credit) usage snapshot."""

    used: int
    limit: int
    tier: str

    @property
    def remaining(self) -> int:
        """Characters (credits) left before the quota is exhausted."""
        return self.limit - self.used

    def covers(self, chars: int) -> bool:
        """Whether ``chars`` more characters fit within the remaining quota."""
        return chars <= self.remaining


def make_client() -> ElevenLabs:
    """Build the ElevenLabs client from ELEVENLABS_API_KEY (KeyError if unset).

    A stray newline is stripped, because the client's error would quote the key.
    """
    from elevenlabs.client import ElevenLabs

    return ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"].strip())


def get_quota() -> Quota | None:
    """Live ElevenLabs usage as a ``Quota``, or None if it can't be fetched.

    Best-effort — returns None on any failure (missing API key, offline, API
    error) so the dry-run report still prints its offline character/credit
    counts. Reads ELEVENLABS_API_KEY from the environment like the synthesiser.
    """
    try:
        client = make_client()
        sub = client.user.subscription.get()
        return Quota(sub.character_count, sub.character_limit, sub.tier)
    except Exception:  # best-effort resilience boundary: any failure hides quota
        logger.debug("ElevenLabs quota lookup failed", exc_info=True)
        return None


def list_voices() -> str:
    """Return a listing of all available ElevenLabs voices (to set in .env)."""
    client = make_client()
    response = client.voices.get_all()
    lines = []
    for voice in response.voices:
        labels = ", ".join(f"{k}={v}" for k, v in (voice.labels or {}).items())
        lines.append(f"{voice.voice_id}  {voice.name}  [{labels}]")
    return "\n".join(lines)


class ElevenLabsSynthesiser:
    """Generates audio for a line of speech via ElevenLabs TTS — no I/O.

    The callable adapter for the model's ``Synthesiser`` port (``__call__``
    takes anything satisfying ``Speech`` and returns a clip). It depends on the
    port, not on ``Utterance``, so a bank chunk (voice = register) and a script
    line (voice = speaker) both go through this one adapter. Persistence is the
    AudioCache's job; the caller decides when to synthesise vs. load.
    """

    def __init__(self, client: ElevenLabs, voice_map: dict[str, str]) -> None:
        self._client = client
        self._voice_map = voice_map

    def __call__(self, speech: Speech) -> PlayableAudio:
        from pydub import AudioSegment

        audio_bytes = self._tts(speech.spoken, self._voice_map[speech.voice])
        seg = self._normalize(
            AudioSegment.from_file(io.BytesIO(audio_bytes), format="mp3")
        )
        logger.info("  synth %s", speech.key)
        return cast(PlayableAudio, seg)

    def _tts(self, text: str, voice_id: str) -> bytes:
        """Generate TTS audio bytes via the ElevenLabs API.

        Raises ContentBlockedError when ElevenLabs refuses the text on
        content-policy grounds; any other API failure stops the run.
        """
        from elevenlabs.core.api_error import ApiError

        # NOTE: no retry. Add a retry/backoff here if transient API errors crop up.
        try:
            audio_iter = self._client.text_to_speech.convert(
                text=text,
                voice_id=voice_id,
                model_id=TTS_MODEL_ID,
                output_format="mp3_44100_128",
            )
            return b"".join(audio_iter)
        except ApiError as e:
            if self._is_content_block(e.body):
                raise ContentBlockedError(text) from e
            raise

    @staticmethod
    def _is_content_block(body: object) -> bool:
        """Whether an ElevenLabs error body reports a content-policy refusal."""
        match body:
            case {"detail": {"status": "content_against_policy"}}:
                return True
            case _:
                return False

    @staticmethod
    def _normalize(segment: AudioSegment, target_dbfs: float = -20.0) -> AudioSegment:
        """Normalize a segment to a target loudness level."""
        return segment.apply_gain(target_dbfs - segment.dBFS)


def voice_map(voices: type[StrEnum]) -> dict[str, str]:
    """The voice id for every member of a voice enum, read from the environment.

    Each member is looked up as ``ELEVENLABS_VOICE_<MEMBER>`` — so ``Register``
    gives the bank voices and ``Speaker`` the script ones, on one convention.
    Voice ids are account-specific credentials-adjacent config, so they live in
    .env beside the API key rather than in a committed file.

    Raises:
        ValueError: If any member has no voice set, naming every missing one.
            Checked up front: discovering it mid-run means a half-synthesised
            batch that has already been billed.
    """
    found = {
        v.value: os.environ.get(f"ELEVENLABS_VOICE_{v.value.upper()}", "")
        for v in voices
    }
    if missing := sorted(k for k, v in found.items() if not v):
        names = ", ".join(f"ELEVENLABS_VOICE_{k.upper()}" for k in missing)
        raise ValueError(f"no voice id set in .env for: {names}")
    return found


def make_synthesiser() -> Synthesiser:
    """Build a synthesiser for the chunk banks, from the environment.

    Reads ELEVENLABS_API_KEY and the per-register voice ids, and returns the
    ready engine for the caller to inject (e.g. into ``ensure_cached``). Raises
    if either is absent — KeyError for the API key, ValueError naming the
    missing voice variables.
    """
    client = make_client()
    return ElevenLabsSynthesiser(client, voice_map(Register))


def transcribe_recording(client: ElevenLabs, recording: Path) -> Sequence[SpokenWord]:
    """Send a recording, audio or video, to ElevenLabs and return its words.

    Never retried: a request that timed out may still have been billed.
    """
    from elevenlabs.types import SpeechToTextChunkResponseModel

    with recording.open("rb") as file:
        response = client.speech_to_text.convert(
            model_id=STT_MODEL_ID,
            file=file,
            language_code=STT_LANGUAGE,
            secondary_language_codes=list(STT_SECONDARY_LANGUAGES),
            diarize=True,
            num_speakers=STT_MAX_SPEAKERS,
            tag_audio_events=False,
            request_options={
                "timeout_in_seconds": STT_TIMEOUT_SECONDS,
                "max_retries": 0,
            },
        )
    if not isinstance(response, SpeechToTextChunkResponseModel):
        raise TypeError(f"expected one transcript, got {type(response).__name__}")
    return response.words


def stitch(clips: Iterable[PlayableAudio], pause_ms: int) -> PlayableAudio:
    """Concatenate clips with a pause after each (the shadowing layout)."""
    from pydub import AudioSegment

    section = cast(PlayableAudio, AudioSegment.empty())
    pause = cast(PlayableAudio, AudioSegment.silent(duration=pause_ms))
    for clip in clips:
        section = section + clip + pause
    return section
