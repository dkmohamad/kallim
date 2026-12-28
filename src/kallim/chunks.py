"""The chunks.csv loader and the Chunks collection — the chunk side of persistence.

``Chunks`` is the domain collection of chunks: it loads chunks.csv
(``Chunks.load``), narrows to a topic (``section``), groups into ``Section``s
(``sections``), and owns the identity lookups harvest/prune dedup on
(``arabic_keys``/``audio_keys``). No audio dependencies live here — the
content-addressed audio cache is ``kallim.cache``.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from .model import Chunk, Register
from .utils import normalize_arabic, read_csv_rows

__all__ = ["Chunks", "Section"]


@dataclass(frozen=True, slots=True)
class Section:
    """Chunks sharing a topic and Arabic register: what the dry run tallies by."""

    topic: str
    register: Register
    chunks: list[Chunk]

    @property
    def label(self) -> str:
        """Human label for the section, e.g. ``greetings (egyptian)``."""
        return f"{self.topic} ({self.register})"


class Chunks(Collection[Chunk]):
    """The collection of chunks, owning the chunk-set operations callers need.

    Loads from CSV (``load``), narrows to one topic (``section``), groups
    into ``Section``s (``sections``), and derives the identity sets
    harvest and prune dedup on: ``arabic_keys`` (diacritics-insensitive dedup) and
    ``audio_keys`` (every utterance's audio content key, for orphan detection).
    """

    def __init__(self, chunks: Iterable[Chunk] = ()) -> None:
        self._chunks = list(chunks)

    @classmethod
    def load(cls, path: Path) -> Chunks:
        """Load the chunks from a CSV.

        Raises:
            FileNotFoundError: If ``path`` doesn't exist.
            ValueError: If a row is malformed/off-taxonomy, or the file is empty.
        """
        chunks = cls(read_csv_rows(path, Chunk.from_row))
        if not chunks:
            raise ValueError(f"no chunks in {path}")
        return chunks

    def __contains__(self, item: object) -> bool:
        return item in self._chunks

    def __iter__(self) -> Iterator[Chunk]:
        return iter(self._chunks)

    def __len__(self) -> int:
        return len(self._chunks)

    def section(self, topic: str | None) -> Chunks:
        """Narrow to a single topic; all chunks when ``topic`` is None.

        Raises:
            ValueError: If ``topic`` is given but no chunk carries it.
        """
        if topic is None:
            return self
        selected = Chunks(c for c in self if c.topic == topic)
        if not selected:
            raise ValueError(f"section {topic!r} not found")
        return selected

    def sections(self) -> list[Section]:
        """Group into ``Section`` units by (topic, Arabic register).

        Preserves first-seen order, so the sections follow the CSV.
        """
        groups: dict[tuple[str, Register], list[Chunk]] = {}
        for chunk in self:
            key = (chunk.topic, chunk.arabic.register)
            groups.setdefault(key, []).append(chunk)
        return [Section(topic, reg, cs) for (topic, reg), cs in groups.items()]

    def arabic_keys(self) -> set[str]:
        """Diacritics-insensitive Arabic identities, for dedup."""
        return {normalize_arabic(c.arabic.text) for c in self._chunks}

    def audio_keys(self) -> set[str]:
        """Content keys of every utterance's audio, for orphan detection."""
        return {utt.key for c in self._chunks for utt in c.utterances}
