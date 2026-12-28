"""Add vocab candidates to the chunk banks, once they have been reviewed.

Reads a candidates CSV written by the ``extract`` skill, checks each row and reports
which are new and which are duplicates. Only with ``--add`` does it append the new ones
to the bank their register belongs to, and only if every bank lints.

New chunks are reviewed in the candidates file, before they reach a bank. Added rows are
uncommitted: ``git diff`` shows them.

All language work, from choosing a phrase to its translation, register and topic,
happens in the skill. This is the part that needs no judgement.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from .config import CHUNKS_CSV, EGYPTIAN_CSV
from .lint import lint_chunks
from .model import Chunk, Register
from .utils import (
    append_csv_rows,
    generate_id,
    normalize_arabic,
    read_csv_rows,
    setup_logging,
)

__all__ = ["BANKS", "Duplicate", "Harvest", "harvest", "load_candidates", "run"]

logger = logging.getLogger(__name__)

# Which bank each register is filed in. The partition is exact — every row in
# chunks.csv is MSA, every row in egyptian.csv is Egyptian — and routing on the
# way in is what keeps it that way. Appending everything to the default bank
# would put dialect rows in the Fuṣḥā bank, where ``--section`` and the Anki
# register tag would both then misreport them.
BANKS: Mapping[Register, Path] = {
    Register.ENGLISH: CHUNKS_CSV,
    Register.MSA: CHUNKS_CSV,
    Register.IRAQI: CHUNKS_CSV,
    Register.EGYPTIAN: EGYPTIAN_CSV,
}


class Duplicate(NamedTuple):
    """A candidate's Arabic, and the chunk or candidate it repeats."""

    arabic: str
    match: str


@dataclass(frozen=True, slots=True)
class Harvest:
    """The new chunks in a candidates file, and the duplicates to skip."""

    by_bank: dict[Path, list[Chunk]]
    duplicates: list[Duplicate]

    @property
    def new(self) -> list[Chunk]:
        """Every new chunk, across all banks."""
        return [chunk for chunks in self.by_bank.values() for chunk in chunks]

    def add(self) -> None:
        """Append each new chunk to its bank."""
        for bank, chunks in self.by_bank.items():
            append_csv_rows(bank, (chunk.to_row() for chunk in chunks))
            logger.info("Appended %d chunks to %s", len(chunks), bank.name)

    def render(self) -> str:
        """Every candidate, under the bank it goes to or as a duplicate."""
        lines = [f"New: {len(self.new)}"]
        for bank, chunks in self.by_bank.items():
            lines += ["", f"  -> {bank.name} ({len(chunks)})"]
            lines += [
                f"     [{c.topic}/{c.priority}]  {c.arabic.text}  {c.english.text}"
                for c in chunks
            ]
        lines += ["", f"Duplicates, skipped: {len(self.duplicates)}"]
        lines += [f"     {arabic}  = {match}" for arabic, match in self.duplicates]
        return "\n".join(lines)


def load_candidates(path: Path) -> list[Chunk]:
    """Load a candidates CSV, giving each row a new id.

    Raises:
        ValueError: If a row is malformed, off-taxonomy or has a blank side.
    """
    return read_csv_rows(path, lambda row: Chunk.from_candidate(row, generate_id()))


def harvest(candidates_path: Path, banks: Mapping[Register, Path]) -> Harvest:
    """Check candidates against the banks and each other, writing nothing.

    Dedups against **every** bank and within the batch, so a vocalized row and
    a bare re-entry of one phrase collapse to a single chunk, and a phrase
    already held in the *other* bank isn't offered again.

    Args:
        candidates_path: The candidates CSV.
        banks: Where each register is filed.

    Returns:
        The new chunks by bank, and the duplicates.

    Raises:
        FileNotFoundError: If a bank is absent, naming it. Treating it as empty
            would dedup against nothing and append rows to a file with no
            header. A bank holding only a header is fine: that is a first
            harvest, not a missing file.
        ValueError: If a candidate, or a row already in a bank, is malformed,
            off-taxonomy or missing its English or Arabic.
    """
    seen: dict[str, str] = {}
    for bank in dict.fromkeys(banks.values()):
        try:
            # Not ``Chunks.load``: that refuses an empty bank, which is right
            # for the commands that *render* one (empty means truncated there)
            # and wrong here, where a header-only bank is a first harvest.
            rows = read_csv_rows(bank, Chunk.from_row)
        except FileNotFoundError:
            raise FileNotFoundError(f"bank not found: {bank}") from None
        for held in rows:
            seen[normalize_arabic(held.arabic.text)] = f"{held} ({bank.name})"

    by_bank: dict[Path, list[Chunk]] = {}
    duplicates: list[Duplicate] = []
    for chunk in load_candidates(candidates_path):
        arabic = chunk.arabic.text
        key = normalize_arabic(arabic)
        if key in seen:
            duplicates.append(Duplicate(arabic, seen[key]))
            continue
        seen[key] = f"{arabic}, kept from this file"
        by_bank.setdefault(banks[chunk.arabic.register], []).append(chunk)
    return Harvest(by_bank, duplicates)


def run(args: argparse.Namespace) -> str:
    """Report what a candidates CSV would add to the banks, or add it."""
    setup_logging()
    result = harvest(Path(args.candidates), BANKS)
    report = result.render()
    if not args.add:
        return f"{report}\n\nNothing added: that needs --add."

    # Refuse to add to the banks while one is already broken.
    lints = {bank: lint_chunks(bank) for bank in dict.fromkeys(BANKS.values())}
    if broken := {bank: text for bank, (text, problems) in lints.items() if problems}:
        details = "".join(f"\n\n{b.name}: {text.strip()}" for b, text in broken.items())
        sys.exit(f"{report}\n\nNothing added, because a bank does not lint.{details}")
    if not result.new:
        return f"{report}\n\nNothing new to add."

    result.add()
    changed = " ".join(bank.name for bank in result.by_bank)
    return f"{report}\n\nAdded, uncommitted. Review with `git diff {changed}`."
