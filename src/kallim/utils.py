"""Cross-cutting helpers: ids, content hashing, CSV writing, run dirs, logging."""

import csv
import hashlib
import logging
import re
import sys
import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from pathlib import Path

from .config import OUTPUT_DIR

__all__ = [
    "append_csv_rows",
    "content_hash",
    "generate_id",
    "make_run_dir",
    "normalize_arabic",
    "read_csv_rows",
    "setup_logging",
    "write_csv_rows",
]

# Tashkīl + tatweel to strip for diacritics-insensitive comparison. The ranges
# are explicit and exclude letters on purpose: a broader class (e.g. ``ؐ-ً``)
# silently deletes Arabic *letters*, collapsing every phrase to "".
_TASHKIL_RE = re.compile(r"[ـً-ْٓ-ٰٟۖ-ۭ]")

# Fold spelling variants that carry no meaning difference for dedup.
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})


def generate_id() -> str:
    """A short random id for a new chunk (8 hex chars)."""
    return uuid.uuid4().hex[:8]


def normalize_arabic(text: str) -> str:
    """Fold Arabic text so vocalized and bare spellings compare equal.

    Strips tashkīl/tatweel, folds alef/ya/ta-marbuta variants, drops
    punctuation, and normalizes whitespace to single spaces (word boundaries
    are kept, so distinct multi-word phrases don't collapse). Used to dedup
    extracted candidates against ``chunks.csv``, whose Arabic mixes vocalized
    and unvocalized rows.
    """
    folded = _TASHKIL_RE.sub("", text).translate(_FOLD)
    kept = "".join(ch if ch.isalnum() else " " for ch in folded)
    return " ".join(kept.split())


def read_csv_rows[Row](path: Path, factory: Callable[[list[str]], Row]) -> list[Row]:
    """Read a CSV: skip the header, build one object per row via ``factory``.

    The symmetric reader to ``write_csv_rows`` — same csv dialect. ``factory`` is
    typically a model's ``from_row`` classmethod. A header-only (or empty) file
    yields an empty list.

    Args:
        path: Source CSV path.
        factory: Builds one object from a raw row (e.g. ``Chunk.from_row``).

    Returns:
        One object per data row (empty for a header-only/empty file).

    Raises:
        FileNotFoundError: If ``path`` doesn't exist.
        ValueError: If ``factory`` refuses a row, naming the file and line.
    """
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader, None)  # skip header (tolerant of an empty file)
        rows: list[Row] = []
        for row in reader:
            try:
                rows.append(factory(row))
            except ValueError as error:
                raise ValueError(f"{path} line {reader.line_num}: {error}") from None
        return rows


def write_csv_rows(
    path: Path, header: Sequence[str], rows: Iterable[Sequence[str]]
) -> None:
    """Write a CSV file: a header row followed by the data rows.

    Args:
        path: Destination CSV path (overwritten).
        header: Column names for the first row (e.g. a model's ``FIELDS``).
        rows: The data rows, each already serialised (e.g. via ``to_row``).
    """
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def append_csv_rows(path: Path, rows: Iterable[Sequence[str]]) -> None:
    """Append data rows to an existing CSV, in ``write_csv_rows``' dialect.

    Uses the same bare ``csv.writer`` defaults as ``write_csv_rows`` (CRLF line
    terminator, minimal quoting), so the overwrite and append directions of a
    file's write policy can't drift apart. A last line with no line ending, as an
    editor may leave it, is ended first, or the first new row would run into it.

    Args:
        path: The CSV to append to (no header written).
        rows: The data rows, each already serialised (e.g. via ``to_row``).
    """
    unended = not path.read_bytes().endswith(b"\n")
    with path.open("a", newline="", encoding="utf-8") as f:
        if unended:
            f.write("\r\n")
        csv.writer(f).writerows(rows)


def content_hash(text: str) -> str:
    """Short, stable (cross-process) content hash for cache invalidation.

    Uses SHA-256, deliberately NOT Python's ``hash()`` / ``__hash__`` — string
    hashing is randomized per process (PYTHONHASHSEED), so it can't be persisted
    and compared across runs.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def make_run_dir() -> Path:
    """Create a timestamped run directory under output/."""
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    run_dir = OUTPUT_DIR / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def setup_logging(run_dir: Path | None = None) -> None:
    """Configure this package's root logger to write to stderr.

    Modules log via ``logging.getLogger(__name__)``, so everything propagates
    to the package logger configured here. If ``run_dir`` is given, also write
    a DEBUG-level run_dir/generate.log; commands without a run directory
    (e.g. harvest) just pass nothing.
    """
    logger = logging.getLogger(__package__)
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.INFO)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    if run_dir is not None:
        fh = logging.FileHandler(run_dir / "generate.log")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        logger.addHandler(fh)
