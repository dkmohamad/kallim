"""Tests for checking vocab candidates and adding them to the chunk banks.

Dedup and validation are what the command itself guarantees, so they are what these
tests pin down.
"""

from argparse import Namespace
from pathlib import Path

import pytest

from kallim.harvest import BANKS, harvest, load_candidates
from kallim.harvest import run as harvest_run
from kallim.model import Chunk, Priority, Register
from kallim.utils import read_csv_rows, write_csv_rows

# The candidate shape without a priority column, taken from the source of truth
# so a schema change flows into these tests instead of passing stale.
_CANDIDATE_HEADER = Chunk.CANDIDATE_FIELDS[:-1]


def _bank(tmp_path: Path, *rows: list[str]) -> Path:
    path = tmp_path / "chunks.csv"
    write_csv_rows(path, Chunk.FIELDS, list(rows))
    return path


def _banks(msa: Path, egyptian: Path | None = None) -> dict[Register, Path]:
    """Route every register to the test's own files: ``BANKS`` has the real ones."""
    egyptian = egyptian if egyptian is not None else msa.parent / "egyptian.csv"
    if not egyptian.exists():
        write_csv_rows(egyptian, Chunk.FIELDS, [])
    return {
        Register.ENGLISH: msa,
        Register.MSA: msa,
        Register.IRAQI: msa,
        Register.EGYPTIAN: egyptian,
    }


def _candidates(tmp_path: Path, header: tuple[str, ...], rows: list[list[str]]) -> Path:
    path = tmp_path / "candidates.csv"
    write_csv_rows(path, header, rows)
    return path


def test_harvest_dedups_within_the_batch_and_against_the_bank(tmp_path: Path) -> None:
    """A batch folds vocalized/bare twins together and drops rows already held.

    Dedup has to consult both the bank and the rows already seen in the same
    batch. Consulting only the bank lets a batch containing two spellings of
    one phrase put both in, and nothing downstream would catch it.
    """
    bank = _bank(tmp_path, ["id0", "سلام عليكم", "hello", "msa", "greetings", "normal"])
    candidates = _candidates(
        tmp_path,
        _CANDIDATE_HEADER,
        [
            ["أُرِيدُ مِنْشَفَة", "I want a towel", "msa", "shopping"],
            ["اريد منشفة", "duplicate spelling", "msa", "shopping"],
            ["سلام عليكم", "already present", "msa", "greetings"],
        ],
    )

    result = harvest(candidates, _banks(bank))

    assert [chunk.arabic.text for chunk in result.new] == ["أُرِيدُ مِنْشَفَة"]
    (repeat, held) = result.duplicates
    assert repeat.arabic == "اريد منشفة" and "this file" in repeat.match
    assert held.arabic == "سلام عليكم"
    assert "id0" in held.match and "chunks.csv" in held.match


def test_harvest_should_change_no_bank_until_told_to_add(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Candidates are reviewed before they reach a bank, so reporting is the default."""
    bank = _bank(tmp_path, ["id0", "سلام عليكم", "hello", "msa", "greetings", "normal"])
    monkeypatch.setattr("kallim.harvest.BANKS", _banks(bank))
    before = bank.read_text(encoding="utf-8")
    candidates = _candidates(
        tmp_path, _CANDIDATE_HEADER, [["شكرا", "thanks", "msa", "greetings"]]
    )

    report = harvest_run(Namespace(candidates=str(candidates), add=False))

    assert "شكرا" in report and "--add" in report
    assert bank.read_text(encoding="utf-8") == before


def test_harvest_should_add_nothing_while_any_bank_is_broken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fault that was there already must not cost the reviewed rows, so none go in."""
    msa, egyptian = _bank(tmp_path), tmp_path / "egyptian.csv"
    held = ["id0", "عايز", "I want", "egyptian", "greetings", "normal"]
    write_csv_rows(egyptian, Chunk.FIELDS, [held, held])
    monkeypatch.setattr("kallim.harvest.BANKS", _banks(msa, egyptian))
    before = msa.read_text(encoding="utf-8")
    candidates = _candidates(
        tmp_path, _CANDIDATE_HEADER, [["شكرا", "thanks", "msa", "greetings"]]
    )

    with pytest.raises(SystemExit, match=r"(?s)Nothing added.*egyptian\.csv"):
        harvest_run(Namespace(candidates=str(candidates), add=True))

    assert msa.read_text(encoding="utf-8") == before


def test_harvest_should_not_run_a_new_row_into_an_unended_last_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An editor can leave the last line unended, and lint can't see that."""
    msa = _bank(tmp_path, ["id0", "سلام", "hello", "msa", "greetings", "normal"])
    msa.write_text(msa.read_text(encoding="utf-8").rstrip(), encoding="utf-8")
    monkeypatch.setattr("kallim.harvest.BANKS", _banks(msa))
    candidates = _candidates(
        tmp_path, _CANDIDATE_HEADER, [["شكرا", "thanks", "msa", "greetings"]]
    )

    harvest_run(Namespace(candidates=str(candidates), add=True))

    assert [c.arabic.text for c in read_csv_rows(msa, Chunk.from_row)] == [
        "سلام",
        "شكرا",
    ]


@pytest.mark.parametrize(
    ("arabic", "english", "message"),
    [
        ("شكرا", "", "candidates.csv line 3: no English.*شكرا"),
        ("شكرا", " ", "no English"),
        ("", "hi", "no Arabic"),
    ],
)
def test_harvest_should_refuse_a_candidate_with_a_blank_side(
    tmp_path: Path, arabic: str, english: str, message: str
) -> None:
    """It would become a card with an empty side, and the row has to be findable."""
    candidates = _candidates(
        tmp_path,
        _CANDIDATE_HEADER,
        [["نعم", "yes", "msa", "greetings"], [arabic, english, "msa", "greetings"]],
    )

    with pytest.raises(ValueError, match=message):
        harvest(candidates, _banks(_bank(tmp_path)))


def test_harvest_carries_candidate_priority_through(tmp_path: Path) -> None:
    """A 5-column candidate keeps its priority; omitted or blank defaults normal.

    Extraction skills may omit the column or leave a cell blank, and a frame's
    high mark has to survive into the bank rather than being reset — while one
    blank cell must not abort the batch.
    """
    bank = _bank(tmp_path)
    candidates = _candidates(
        tmp_path,
        Chunk.CANDIDATE_FIELDS,
        [
            ["تَعَوَّدْتُ عَلَى...", "I became accustomed to...", "msa", "language", "high"],
            ["سلام عليكم", "hello", "msa", "greetings"],
            ["مع السلامة", "goodbye", "msa", "greetings", ""],
        ],
    )

    new = harvest(candidates, _banks(bank)).new

    assert [c.priority for c in new] == [
        Priority.HIGH,
        Priority.NORMAL,
        Priority.NORMAL,
    ]


def test_harvest_is_idempotent(tmp_path: Path) -> None:
    """Re-running over the same candidates adds nothing the second time.

    Without this a repeated command silently duplicates every chunk, and with
    it every future Anki card and cached clip.
    """
    bank = _bank(tmp_path)
    candidates = _candidates(
        tmp_path,
        _CANDIDATE_HEADER,
        [["شكرا جزيلا", "thanks a lot", "msa", "greetings"]],
    )

    first = harvest(candidates, _banks(bank))
    first.add()
    second = harvest(candidates, _banks(bank))
    second.add()

    assert (len(first.new), len(second.new)) == (1, 0)
    assert bank.read_text(encoding="utf-8").count("شكرا جزيلا") == 1


def test_harvest_raises_when_the_bank_is_absent(tmp_path: Path) -> None:
    """A missing bank is an error, never an empty one.

    Treating it as empty would append rows to a file with no header and dedup
    them against nothing — the same failure `prune` guards one layer up.
    """
    candidates = _candidates(
        tmp_path, _CANDIDATE_HEADER, [["شكرا", "thanks", "msa", "greetings"]]
    )

    with pytest.raises(FileNotFoundError, match="bank not found"):
        harvest(candidates, _banks(tmp_path / "nope.csv"))


def test_harvest_rejects_an_off_taxonomy_candidate_before_writing(
    tmp_path: Path,
) -> None:
    """An unregistered topic stops the batch with the bank untouched.

    Validation has to happen before the append, or a bad row lands in the bank
    and the only evidence is a lint failure afterwards.
    """
    bank = _bank(
        tmp_path, ["id0", "سلام عليكم", "hello", "egyptian", "greetings", "normal"]
    )
    before = bank.read_text(encoding="utf-8")
    candidates = _candidates(
        tmp_path, _CANDIDATE_HEADER, [["شكرا", "thanks", "msa", "not_a_topic"]]
    )

    with pytest.raises(ValueError, match="not_a_topic"):
        harvest(candidates, _banks(bank))

    assert bank.read_text(encoding="utf-8") == before


def test_load_candidates_explains_a_bare_word_list(tmp_path: Path) -> None:
    """A word list names the columns it is missing rather than failing opaquely.

    It is the likeliest wrong input, and the error is what tells the skill it
    needs to assign a register and a topic rather than dump vocabulary.
    """
    path = tmp_path / "words.csv"
    path.write_text("arabic\nشكرا\n", encoding="utf-8")

    with pytest.raises(ValueError, match="register"):
        load_candidates(path)


def test_a_candidate_is_routed_to_the_bank_for_its_register(tmp_path: Path) -> None:
    """Egyptian lands in the Egyptian bank, MSA in chunks.csv.

    The banks are register-partitioned exactly — every row in chunks.csv is
    MSA, every row in egyptian.csv is Egyptian. Appending both to one bank puts
    dialect rows in the Fusha bank, where `--section` and the Anki register tag
    would then both misreport them.
    """
    msa, egy = _bank(tmp_path), tmp_path / "egyptian.csv"
    candidates = _candidates(
        tmp_path,
        _CANDIDATE_HEADER,
        [
            ["مَرْحَبًا", "hello", "msa", "greetings"],
            ["عايز منشفة", "I want a towel", "egyptian", "hotel"],
        ],
    )

    result = harvest(candidates, _banks(msa, egy))
    result.add()

    assert {b.name: len(c) for b, c in result.by_bank.items()} == {
        "chunks.csv": 1,
        "egyptian.csv": 1,
    }
    assert "عايز منشفة" in egy.read_text(encoding="utf-8")
    assert "عايز منشفة" not in msa.read_text(encoding="utf-8")


def test_dedup_consults_every_bank_not_just_the_destination(tmp_path: Path) -> None:
    """A phrase already held in the other bank is not appended again.

    Checking only the destination lets an Egyptian phrase already in
    egyptian.csv be re-added — the same one-bank blindness that would make
    `prune` delete the other bank's audio.
    """
    msa = tmp_path / "chunks.csv"
    write_csv_rows(
        msa, Chunk.FIELDS, [["id0", "مَرْحَبًا", "hello", "msa", "greetings", "normal"]]
    )
    egy = tmp_path / "egyptian.csv"
    write_csv_rows(
        egy,
        Chunk.FIELDS,
        [["id1", "عايز منشفة", "I want a towel", "egyptian", "hotel", "normal"]],
    )
    candidates = _candidates(
        tmp_path,
        _CANDIDATE_HEADER,
        [["عايِز مَنْشَفَة", "I want a towel", "egyptian", "hotel"]],
    )

    result = harvest(candidates, _banks(msa, egy))

    assert (len(result.new), len(result.duplicates)) == (0, 1)


# --- the default routing map -------------------------------------------------
# Every test above supplies its own bank map, so none of them exercises the real
# one. That gap is exactly where the routing bug lived: `harvest` sent every
# register to chunks.csv and the suite was green, because no test ever used the
# map the command actually runs with. These three cover it.


def test_the_default_bank_map_covers_every_register() -> None:
    """Every register has a bank, so no candidate can be unroutable.

    A missing entry is a bare KeyError, which names no row and no bank.
    """
    assert set(BANKS) == set(Register)


def test_the_default_bank_map_keeps_egyptian_apart(tmp_path: Path) -> None:
    """Egyptian is filed separately from everything else.

    This is the invariant the banks are built on, and the one the original
    routing bug broke: with every register pointing at chunks.csv the suite
    stayed green because no test used the default map.
    """
    assert BANKS[Register.EGYPTIAN] != BANKS[Register.MSA]
    assert BANKS[Register.EGYPTIAN].name == "egyptian.csv"
    assert {BANKS[r].name for r in Register if r is not Register.EGYPTIAN} == {
        "chunks.csv"
    }


def test_every_real_bank_holds_only_its_own_register() -> None:
    """The committed banks match the partition the routing map asserts.

    Reads the real banks, so it catches a misfiled row however it arrived — a
    hand edit, a paste, or a harvest that routed wrongly. Read-only: it is the
    standing version of the smoke test that found the routing bug, without the
    smoke test's ability to write to tracked files.
    """
    for bank in set(BANKS.values()):
        for line, chunk in enumerate(read_csv_rows(bank, Chunk.from_row), start=2):
            assert BANKS[chunk.arabic.register] == bank, (
                f"{bank.name}:{line} ({chunk.id}) is {chunk.arabic.register}, "
                f"which belongs in {BANKS[chunk.arabic.register].name}"
            )


def test_run_harvests_end_to_end_against_substituted_banks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The CLI path — harvest, route, lint, render — over real bank content.

    The unit tests call `harvest` directly, so nothing covered `run`: the lint
    of each written bank, and the report it composes from them. Substitutes the
    banks for copies under tmp_path, so a routing mistake here cannot reach the
    tracked files, which is how the manual smoke test once appended nine rows
    to them.
    """
    banks = {}
    for register, real in BANKS.items():
        copy = tmp_path / real.name
        if not copy.exists():
            copy.write_bytes(real.read_bytes())
        banks[register] = copy
    monkeypatch.setattr("kallim.harvest.BANKS", banks)

    candidates = _candidates(
        tmp_path,
        Chunk.CANDIDATE_FIELDS,
        [
            ["هَذَا اِخْتِبَارٌ فَقَط", "This is only a test", "msa", "history", "high"],
            [
                "عايز حاجة تانية",
                "something else entirely",
                "egyptian",
                "shopping",
                "normal",
            ],
        ],
    )
    report = harvest_run(Namespace(candidates=str(candidates), add=True))

    assert "chunks.csv (1)" in report and "egyptian.csv (1)" in report
    assert "git diff chunks.csv egyptian.csv" in report
    assert "عايز حاجة تانية" in banks[Register.EGYPTIAN].read_text(encoding="utf-8")
    assert "عايز حاجة تانية" not in banks[Register.MSA].read_text(encoding="utf-8")
