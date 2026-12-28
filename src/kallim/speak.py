"""Read a text aloud as one MP3, exactly as it is written.

What is said, in which voice and with what silences is all in the text
(``kallim.transcript``). To hear something different, change the text.

Dry run by default: the cost is reported and nothing is spent until ``--render``.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, cast

from dotenv import load_dotenv

from .audio import ElevenLabsSynthesiser, Quota, get_quota, make_client, voice_map
from .cache import AudioCache, needs_synth
from .config import AUDIO_DIR, SCRIPT_AUDIO_DIR, TTS_MAX_CHARS, TTS_MODEL_ID
from .model import ContentBlockedError, PlayableAudio, Synthesiser
from .transcript import Line, Transcript

if TYPE_CHECKING:
    from pydub import AudioSegment

__all__ = ["SPOKEN_SUFFIX", "due", "run", "stitch", "synthesise"]

# What the MP3's file name ends with, after the text's own name. Never just ".mp3",
# which beside a lesson's transcript is the lesson's recording.
SPOKEN_SUFFIX = "-spoken.mp3"

# The silence for each blank line, and between two lines with none.
_SILENCE_MS = 800


def due(lines: Sequence[Line], clips: AudioCache, *, force: bool) -> list[Line]:
    """The lines to pay for, each once however often it is said."""
    missing = {ln.key: ln for ln in lines if needs_synth(ln, clips, force=force)}
    return list(missing.values())


def synthesise(lines: Sequence[Line], synth: Synthesiser, clips: AudioCache) -> None:
    """Make and keep a clip for each line.

    Raises:
        ValueError: If the voice refuses a line. A track without it would no longer
            be the text.
    """
    for line in lines:
        try:
            clips[line.key] = synth(line)
        except ContentBlockedError as exc:
            raise ValueError(
                f"the voice refuses to say {line.text!r}, so there is no MP3. "
                "Reword it or take it out: the clips already made are kept."
            ) from exc


def stitch(lines: Sequence[Line], clips: AudioCache) -> PlayableAudio:
    """Lay the clips out in order, with each line's silence before it."""
    from pydub import AudioSegment

    decoded = {key: clips[key] for key in {line.key for line in lines}}
    track = AudioSegment.empty()
    for line in lines:
        if len(track):
            track += AudioSegment.silent(duration=_SILENCE_MS * max(1, line.blanks))
        track += cast("AudioSegment", decoded[line.key])
    return cast(PlayableAudio, track)


def run(args: argparse.Namespace) -> str:
    """Read a text aloud (dry run unless ``--render``).

    Raises:
        ValueError: If the text can't be read, a line is too long to say, or the
            quota won't cover it. Finding out part-way would pay for clips and
            leave no MP3.
    """
    load_dotenv()
    path = Path(args.text)
    lines = Transcript.parse(path.read_text(encoding="utf-8")).lines
    for line in lines:
        if len(line.text) > TTS_MAX_CHARS:
            raise ValueError(
                f"a line is over {TTS_MAX_CHARS:,} characters, so break it up: "
                f"{line.text[:60]!r}"
            )
    clips = AudioCache(SCRIPT_AUDIO_DIR, AUDIO_DIR)
    to_make = due(lines, clips, force=args.force)
    cost = sum(len(line.spoken) for line in to_make)
    quota = get_quota()
    report = _report(lines, len(to_make), cost, quota)
    if not args.render:
        return f"{report}\n\nDry run: nothing synthesised. Re-run with --render."
    if to_make and quota and not quota.covers(cost):
        raise ValueError(f"not enough credits, so nothing was synthesised.\n{report}")

    if to_make:
        voices = voice_map({line.voice for line in to_make})
        synthesise(to_make, ElevenLabsSynthesiser(make_client(), voices), clips)
    track = cast("AudioSegment", stitch(lines, clips))
    mp3 = path.with_name(path.stem + SPOKEN_SUFFIX)
    track.export(str(mp3), format="mp3", bitrate="128k", tags={"title": path.stem})
    minutes, seconds = divmod(len(track) // 1000, 60)
    return f"{report}\n\nWritten: {mp3}  ({minutes}m {seconds:02d}s)"


def _report(lines: Sequence[Line], clips: int, cost: int, quota: Quota | None) -> str:
    voices = ", ".join(sorted({str(line.voice) for line in lines}))
    left = (
        f"{quota.remaining:,} of {quota.limit:,} ({quota.tier})"
        if quota
        else "unknown (no permission, or offline)"
    )
    return "\n".join(
        [
            f"Lines:     {len(lines)}, in these voices: {voices}",
            f"To synth:  {clips} clips, {cost:,} credits ({TTS_MODEL_ID})",
            f"Left:      {left}",
        ]
    )
