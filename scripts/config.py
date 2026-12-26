"""Kallim project paths and constants — the canonical settings everything shares."""

from pathlib import Path

__all__ = [
    "AUDIO_DIR",
    "BANK_CSVS",
    "CHUNKS_CSV",
    "EGYPTIAN_CSV",
    "OUTPUT_DIR",
    "PROJECT_ROOT",
    "SCRATCH_DIR",
    "SCRIPT_AUDIO_DIR",
    "SHADOW_AUDIO_DIR",
    "STT_LANGUAGE",
    "STT_MAX_SPEAKERS",
    "STT_MODEL_ID",
    "STT_SECONDARY_LANGUAGES",
    "STT_TIMEOUT_SECONDS",
    "TRANSCRIPTS_DIR",
    "TTS_MODEL_ID",
    "VOCAB_PAIRS_CSV",
    "anki_collection",
]

# The ElevenLabs model every utterance is synthesised with. It bills one credit
# per character, so a plan's character total is its credit cost. Load-bearing for
# both the synthesis call (audio._tts) and the dry-run cost claim (plan), so it
# lives here once rather than as a literal in each.
TTS_MODEL_ID = "eleven_multilingual_v2"

# How a lesson recording is transcribed. Lessons are in Arabic with some English,
# and ElevenLabs is more accurate on mixed speech when told both languages.
STT_MODEL_ID = "scribe_v3"
STT_LANGUAGE = "ar"
STT_SECONDARY_LANGUAGES = ("en",)
# A lesson is one teacher and one student. Without a limit, one of them can come
# back as two speakers part-way through.
STT_MAX_SPEAKERS = 2
# An hour-long recording can take longer than the client's four-minute default.
STT_TIMEOUT_SECONDS = 1800

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = PROJECT_ROOT / "audio"
OUTPUT_DIR = PROJECT_ROOT / "output"
SCRATCH_DIR = PROJECT_ROOT / "scratch"  # gitignored; transient working files
TRANSCRIPTS_DIR = PROJECT_ROOT / "transcripts"  # gitignored; private lessons
CHUNKS_CSV = PROJECT_ROOT / "chunks.csv"

# The Egyptian bank, frozen and out of the default scope. Its job is reception —
# understanding songs, media, and a future trip — not production, so it is not
# drilled and not rendered by default. Reach it with ``--input egyptian.csv``.
EGYPTIAN_CSV = PROJECT_ROOT / "egyptian.csv"

# Every chunk file whose audio must stay in the cache. ``prune`` unions these:
# a key live in *any* bank is not an orphan, so freezing a register can't make
# its audio look deletable.
BANK_CSVS = (CHUNKS_CSV, EGYPTIAN_CSV)

# Script audio is cached apart from the bank audio, and this is load-bearing:
# ``prune`` deletes every file in AUDIO_DIR whose key no chunk produces, so a
# script clip living there would be read as an orphan and deleted on the next
# ``prune --apply``. A separate directory is never walked by prune.
SCRIPT_AUDIO_DIR = PROJECT_ROOT / "audio-scripts"

# Reading-material shadowing clips, kept apart from AUDIO_DIR for the same
# reason: their lines are in no bank, so prune would delete them all.
SHADOW_AUDIO_DIR = PROJECT_ROOT / "audio-shadow"

# Where an extraction skill drops its candidates. `kallim harvest` reads this,
# dedups, ids and validates, and appends straight into a bank — there is no
# staging CSV between the two, because git already distinguishes the rows that
# have changed from the rows that are committed.
VOCAB_PAIRS_CSV = SCRATCH_DIR / "vocab_pairs.csv"


def anki_collection() -> Path:
    """Desktop Anki's collection for its default profile on Linux.

    A function, not a constant, so the home directory is read when a command
    needs it rather than whenever this module is imported.
    """
    return Path.home() / ".local/share/Anki2/User 1/collection.anki2"
