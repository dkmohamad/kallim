"""The audio cache and its mp3 codec — the audio side of persistence.

``AudioCache`` is a MutableMapping of ``key`` to an ``<key>.mp3`` file, a live
view of the cache dir (assignment writes, access decodes, del unlinks). It
encodes/decodes through a ``Codec``, the single place this module imports pydub;
the cache builds its codec lazily, so commands that only delete cache files
(prune) never load pydub. PLC0415 is waived here in pyproject for that one
import. The chunk-side loader/grouping lives in ``kallim.chunks``.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, MutableMapping
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, cast

from .config import AUDIO_DIR
from .model import Chunk, ContentBlockedError, PlayableAudio, Speech, Synthesiser

if TYPE_CHECKING:
    from pydub import AudioSegment

__all__ = [
    "AudioCache",
    "Codec",
    "ensure_cached",
    "needs_synth",
]

logger = logging.getLogger(__name__)


class Codec:
    """Reads and writes mp3 files, for the cache and for a finished track.

    Holds both directions so encode and decode can't drift onto different
    assumptions about whether pydub is loaded: building a Codec imports it once,
    up front, and both methods go through that.
    """

    def __init__(self) -> None:
        from pydub import AudioSegment

        self._segment = AudioSegment

    def decode(self, path: Path) -> PlayableAudio:
        """Read an mp3 file into a playable clip."""
        return cast(PlayableAudio, self._segment.from_file(str(path), format="mp3"))

    def encode(self, audio: PlayableAudio, path: Path, title: str = "") -> None:
        """Write a playable clip to an mp3 file, with a title for a player to show."""
        tags = {"title": title} if title else None
        segment = cast("AudioSegment", audio)
        segment.export(str(path), format="mp3", bitrate="128k", tags=tags)


class AudioCache(MutableMapping[str, PlayableAudio]):
    """Content-addressed audio cache: key <-> ``audio_dir/<key>.mp3``.

    A live filesystem view — ``cache[key] = audio`` exports immediately,
    ``cache[key]`` decodes on access, ``del cache[key]`` unlinks. No load/save
    step. Iterating yields the cached keys (file stems), so prune is
    ``set(cache) - live_keys``. The mp3 ``Codec`` is built lazily on first
    read/write, so a delete-only pass (prune) never loads pydub.

    A clip already in one of the ``others`` is used, replaced or deleted where it is,
    so that it is never paid for twice. They aren't iterated.
    """

    def __init__(self, audio_dir: Path = AUDIO_DIR, *others: Path) -> None:
        self._dir = audio_dir
        self._others = others

    @cached_property
    def _codec(self) -> Codec:
        return Codec()

    def path(self, key: str) -> Path:
        """Where the clip is, or where a new one goes."""
        name = f"{key}.mp3"
        found = (folder / name for folder in (self._dir, *self._others))
        return next((path for path in found if path.exists()), self._dir / name)

    def file(self, key: str) -> Path:
        """The cached audio file for ``key``; KeyError when it has no audio."""
        path = self.path(key)
        if not path.exists():
            raise KeyError(key)
        return path

    def __getitem__(self, key: str) -> PlayableAudio:
        return self._codec.decode(self.file(key))

    def __setitem__(self, key: str, audio: PlayableAudio) -> None:
        self._dir.mkdir(exist_ok=True)
        self._codec.encode(audio, self.path(key))

    def __delitem__(self, key: str) -> None:
        try:
            self.path(key).unlink()
        except FileNotFoundError:
            raise KeyError(key) from None

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and self.path(key).exists()

    def __iter__(self) -> Iterator[str]:
        return (p.stem for p in self._dir.glob("*.mp3"))

    def __len__(self) -> int:
        return sum(1 for _ in self._dir.glob("*.mp3"))


def needs_synth(utt: Speech, cache: AudioCache, *, force: bool) -> bool:
    """Whether a line must be synthesised: a cache miss, or ``force``.

    The one place the synth-vs-reuse decision lives, so the dry-run plan and the
    real run can't drift on it.
    """
    return force or utt.key not in cache


def ensure_cached(
    chunk: Chunk,
    synth: Synthesiser,
    cache: AudioCache,
    *,
    force: bool = False,
) -> None:
    """Ensure both of a chunk's utterances have audio in the cache.

    Synthesises (via ``synth``) any utterance that is missing, or every one when
    ``force`` is set. An utterance the provider refuses on content-policy
    grounds is skipped with a warning — it simply stays out of the cache, and
    consumers pass over utterances that have no audio. Any other synthesis
    failure still propagates. The caller then reads back what it needs — the
    decoded clip (``cache[key]``) or the file (``cache.file(key)``), both of
    which raise KeyError for an utterance left without audio.

    Args:
        chunk: The chunk whose English + Arabic audio to materialise.
        synth: The synthesiser to call on a cache miss.
        cache: The audio cache to populate.
        force: Re-synthesise even when a cached file already exists.
    """
    for utt in chunk.utterances:
        if needs_synth(utt, cache, force=force):
            try:
                cache[utt.key] = synth(utt)
            except ContentBlockedError:
                logger.warning("  blocked by TTS content policy: %s", utt)
