"""Write bank chunks out as texts for ``kallim speak`` to read aloud.

Each chunk is its English, a silence to say it in Arabic yourself, and its Arabic,
with a silence to say it again before the next. Makes no audio, and costs nothing.
"""

import argparse
from collections.abc import Iterable
from pathlib import Path

from . import anki_progress
from .chunks import Chunks
from .model import Chunk, Utterance
from .transcript import LABELS, Transcript
from .utils import make_run_dir

__all__ = ["compose", "run"]

# Three blank lines: about two and a half seconds.
_SILENCE = "\n" * 4

_LABEL_OF = {voice: label for label, voice in LABELS.items()}

# The name of the text made from what is being learned in Anki.
_ANKI_NAME = "learning"


def compose(chunks: Iterable[Chunk]) -> str:
    """The text of some chunks, without the reader's notes a voice leaves out.

    Raises:
        ValueError: If ``speak`` would misread a chunk, alone or among the others.
    """
    lines = (
        line
        for chunk in chunks
        for line in (
            _labelled(chunk.english),
            _labelled(chunk.arabic),
        )
    )
    text = _SILENCE.join(lines) + "\n"
    # A label on one chunk can make another's words look like an unknown label.
    Transcript.parse(text)
    return text


def run(args: argparse.Namespace) -> str:
    """Write one topic, what is being learned in Anki, or every topic.

    Raises:
        ValueError: If no chunk has the topic, none is being learned, or one can't be
            spoken. Nothing is written then.
        FileNotFoundError: If there is no bank, or no Anki collection.
    """
    bank = Chunks.load(Path(args.input))
    if args.anki:
        collection = Path(args.collection)
        learning = anki_progress.learning(bank, collection, args.max_ivl)
        if not learning:
            raise ValueError(
                f"no Kallim cards in learning in {collection}: sync desktop Anki first?"
            )
        by_topic = (chunk for part in learning.sections() for chunk in part.chunks)
        texts = {_ANKI_NAME: Chunks(by_topic)}
    else:
        topics = [args.topic] if args.topic else dict.fromkeys(c.topic for c in bank)
        texts = {topic: bank.section(topic) for topic in topics}

    composed = {name: compose(chunks) for name, chunks in texts.items()}
    run_dir = make_run_dir()
    written: list[str] = []
    for name, chunks in texts.items():
        path = run_dir / f"{name}.txt"
        path.write_text(composed[name], encoding="utf-8")
        written.append(f"  {path}  ({len(chunks)} chunks)")
    return "\n".join(["Written:", *written])


def _labelled(utterance: Utterance) -> str:
    """What is said, with a label if ``speak`` would otherwise use another voice.

    Raises:
        ValueError: If ``speak`` would get the voice or the words wrong even so.
    """
    said = utterance.spoken
    for text in (said, f"{_LABEL_OF[utterance.register]}: {said}"):
        heard = [(line.voice, line.text) for line in Transcript.parse(text).lines]
        # Without letters or a label, it would be said like the line before it.
        settled = text != said or any(map(str.isalpha, said))
        if settled and heard == [(utterance.register, said)]:
            return text
    raise ValueError(f"can't be spoken in the {utterance.register} voice: {said!r}")
