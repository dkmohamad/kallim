#!/usr/bin/env python3
"""Kallim CLI — unified entrypoint for all commands.

Each subparser declares its own flags once and binds its command's ``run(args)``
via ``set_defaults(func=...)``; ``main`` parses and calls ``args.func(args)``.
"""

import argparse
from collections.abc import Callable

from scripts import (
    generate,
    generate_anki,
    harvest,
    lesson,
    lint,
    prune,
    script,
    shadow,
    tags,
    transcribe,
)
from scripts.config import CHUNKS_CSV, anki_collection
from scripts.drive import make_drive_storage

__all__ = ["main"]

# A review card counts as still being learned until its interval passes this
# many days. Past it the card is settled, and shadowing it adds little.
_ANKI_MAX_IVL = 21


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="kallim",
        description="Arabic language learning toolkit",
    )
    sub = parser.add_subparsers(dest="command")

    gen = sub.add_parser("generate", help="Generate shadowing audio from chunks.csv")
    gen.add_argument(
        "--input", "-i", default=str(CHUNKS_CSV), help="Path to chunks CSV file"
    )
    gen.add_argument("--section", "-s", help="Process only chunks with this topic")
    gen.add_argument(
        "--pause",
        type=float,
        default=2.0,
        help="Pause duration in seconds (between English/Arabic and between chunks)",
    )
    gen.add_argument(
        "--force",
        action="store_true",
        help="Regenerate audio even when the cached file exists",
    )
    gen.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be synthesised (and its credit cost) without doing it",
    )
    gen.set_defaults(func=generate.run)

    anki = sub.add_parser("anki", help="Generate Anki flashcard deck from chunks.csv")
    anki.add_argument(
        "--input", "-i", default=str(CHUNKS_CSV), help="Path to chunks CSV file"
    )
    anki.add_argument(
        "--output",
        "-o",
        help="Output .apkg path (default: <run_dir>/kallim_arabic.apkg)",
    )
    anki.add_argument("--section", "-s", help="Process only chunks with this topic")
    anki.add_argument(
        "--no-audio", action="store_true", help="Generate text-only cards (no TTS)"
    )
    anki.add_argument(
        "--force",
        action="store_true",
        help="Regenerate audio even when the cached file exists",
    )
    anki.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be synthesised (and its credit cost) without doing it",
    )
    anki.set_defaults(func=generate_anki.run)

    har = sub.add_parser(
        "harvest",
        help="Dedup + id + validate vocab candidates into chunks.csv, then lint",
    )
    har.add_argument(
        "candidates",
        nargs="?",
        help="Path to candidates CSV (arabic,english,register,topic and "
        "optionally priority). Defaults to vocab_pairs.csv.",
    )
    har.set_defaults(func=harvest.run)

    scr = sub.add_parser(
        "script", help="Voice a clean lesson transcript as a two-voice Arabic MP3"
    )
    scr.add_argument("transcript", help="The clean transcript. The MP3 goes beside it.")
    scr.add_argument(
        "--render",
        action="store_true",
        help="Actually synthesise and stitch (default is a dry run with costs)",
    )
    scr.add_argument(
        "--force",
        action="store_true",
        help="Re-synthesise every sentence even when its clip is cached",
    )
    scr.set_defaults(func=script.run)

    shd = sub.add_parser(
        "shadow",
        help="Render English-then-Arabic shadowing audio from a transcript or a topic",
    )
    src = shd.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "transcript",
        nargs="?",
        help="An approved reading-material transcript, <slug>-transcript.md",
    )
    src.add_argument("--topic", help="Shadow one topic of a bank instead")
    src.add_argument(
        "--anki",
        action="store_true",
        help="Shadow the bank chunks being learned in Anki instead",
    )
    shd.add_argument(
        "--input",
        "-i",
        default=str(CHUNKS_CSV),
        help="The bank --topic and --anki read from",
    )
    shd.add_argument(
        "--collection",
        default=str(anki_collection()),
        help="Only with --anki: the collection to read (sync desktop Anki first)",
    )
    shd.add_argument(
        "--max-ivl",
        type=int,
        default=_ANKI_MAX_IVL,
        help="Only with --anki: days of interval past which a card is learned",
    )
    shd.add_argument(
        "--pause",
        type=float,
        default=2.5,
        help="Gap after each English and each Arabic clip, in seconds",
    )
    shd.add_argument(
        "--render",
        action="store_true",
        help="Actually synthesise and stitch (default is a dry run with costs)",
    )
    shd.add_argument(
        "--force",
        action="store_true",
        help="Re-synthesise every clip even when it is cached",
    )
    shd.set_defaults(func=shadow.run)

    _add_lesson_commands(sub.add_parser)

    voices = sub.add_parser("voices", help="List available ElevenLabs voices")
    voices.set_defaults(func=generate.list_installed_voices)

    tag = sub.add_parser(
        "tags", help="List the topic registry and each topic's description"
    )
    tag.set_defaults(func=tags.run)

    lnt = sub.add_parser(
        "lint", help="Validate a chunk bank: register, topic and priority"
    )
    lnt.add_argument(
        "input", nargs="?", help="Path to chunks CSV file. Defaults to chunks.csv."
    )
    lnt.set_defaults(func=lint.run)

    prn = sub.add_parser(
        "prune", help="Delete orphaned audio cache files (stale or removed)"
    )
    prn.add_argument(
        "--apply", action="store_true", help="Actually delete (default is a dry run)"
    )
    prn.set_defaults(func=prune.run)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        raise SystemExit(1)
    # Commands return the text to display (or None); the CLI is the one place
    # that prints — every other module returns strings (enforced by ruff T20).
    output = args.func(args)
    if output is not None:
        print(output)


def _add_lesson_commands(add_parser: Callable[..., argparse.ArgumentParser]) -> None:
    trn = add_parser(
        "transcribe",
        help="Transcribe a lesson recording (audio or video)",
        description="Waits up to 30 minutes for ElevenLabs. Run a long one in the "
        "background: a run that is killed may still be charged.",
    )
    trn.add_argument("recording", help="Path to the recording")
    trn.add_argument(
        "--output",
        "-o",
        help="Transcript path (default: transcripts/<recording>-raw.txt). "
        "An MP3 made from the recording goes beside it.",
    )
    trn.add_argument(
        "--force",
        action="store_true",
        help="Transcribe again, and pay again, even when the transcript exists",
    )
    trn.set_defaults(func=transcribe.run)

    ftc = add_parser(
        "fetch", help="Copy the oldest waiting lesson from shared storage (cloud only)"
    )
    ftc.set_defaults(func=_with_drive(lesson.run_fetch))

    psh = add_parser(
        "push", help="Save a fetched lesson's new files to shared storage (cloud only)"
    )
    psh.add_argument("folder", help="The folder that `fetch` made")
    psh.add_argument(
        "--status",
        choices=[status.value for status in lesson.Status],
        help="Record where the lesson has got to, once everything is saved",
    )
    psh.set_defaults(func=_with_drive(lesson.run_push))


def _with_drive(
    run: Callable[[lesson.LessonStorage, argparse.Namespace], str],
) -> Callable[[argparse.Namespace], str]:
    """Run a lesson command on Google Drive, the only place Drive is chosen."""
    return lambda args: run(make_drive_storage(), args)


if __name__ == "__main__":
    main()
