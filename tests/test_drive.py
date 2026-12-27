"""Tests for lessons kept in the shared drive, against a fake Drive."""

import datetime
import hashlib
import logging
from pathlib import Path
from typing import Any, cast

import pytest
from requests import Session

from scripts.drive import DriveStorage
from scripts.lesson import LessonId, Part, Status

_DRIVE = "drive-id"
_LESSON = LessonId("folder")
_NAME = "[Arabic lesson] 2026-12-16"
_CONTENT = b"what Drive sends"


def _file(name: str, mime_type: str = "text/plain", md5: str = "") -> dict[str, Any]:
    return {
        "id": name,
        "name": name,
        "mimeType": mime_type,
        "parents": [_LESSON],
        "md5Checksum": md5 or hashlib.md5(_CONTENT).hexdigest(),
    }


def _folder(name: str = _NAME) -> dict[str, Any]:
    return {
        "id": _LESSON,
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [_DRIVE],
    }


_RECORDING = _file("Lesson – Recording", "video/mp4")
_CLIP = _file("homework.mp3", "audio/mpeg")


class _Reply:
    def __init__(
        self, body: dict[str, Any], location: str = "", content: bytes = _CONTENT
    ) -> None:
        self._body = body
        self.content = content
        self.headers = {"Location": location}

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, Any]:
        return self._body

    def iter_content(self, _size: int) -> list[bytes]:
        return [self.content]

    def __enter__(self) -> "_Reply":
        return self

    def __exit__(self, *_: object) -> None:
        pass


class _FakeHttp:
    """Serves pages of files, and keeps what is uploaded."""

    def __init__(
        self,
        *pages: list[dict[str, Any]],
        md5: str | None = None,
        content: str | None = None,
    ) -> None:
        self._pages = pages
        self._md5 = md5
        self._served = _CONTENT if content is None else content.encode()
        self.method = ""
        self.metadata: dict[str, Any] = {}
        self.content = b""
        self.url = ""

    def get(self, url: str, params: dict[str, str], **_: Any) -> _Reply:
        self.url = url
        if params.get("alt") == "media":
            return _Reply({}, content=self._served)
        number = int(params.get("pageToken", "0"))
        page: dict[str, Any] = {"files": self._pages[number]}
        if number + 1 < len(self._pages):
            page["nextPageToken"] = str(number + 1)
        return _Reply(page)

    def request(self, method: str, url: str, json: dict[str, Any], **_: Any) -> _Reply:
        self.method, self.url = method, url
        self.metadata = json
        return _Reply({}, location="upload-here")

    def put(self, url: str, data: bytes, **_: Any) -> _Reply:
        assert url == "upload-here"
        self.content = data
        return _Reply({"md5Checksum": self._md5 or hashlib.md5(data).hexdigest()})


def _drive(http: _FakeHttp) -> DriveStorage:
    return DriveStorage(cast(Session, http), _DRIVE)


@pytest.mark.parametrize("name", ["[Arabic lesson] test - 2026/12/16 17:04 GMT", _NAME])
def test_lesson_date_should_be_read_from_either_folder_style(name: str) -> None:
    """Meet's folder names and hand-made ones give the same date."""
    [lesson] = _drive(_FakeHttp([_folder(name)])).lessons()

    assert lesson.date == datetime.date(2026, 12, 16)


def test_lessons_should_know_each_part_by_its_name() -> None:
    """Every file kallim saves is recognised, so no step is paid for twice.

    The MP3 it made is never taken for the recording, although a past lesson's
    recording is itself an MP3.
    """
    audio = _file("audio.mp3", "audio/mpeg")
    others = [
        _file("recording.mp3", "audio/mpeg"),
        _file("raw transcript.txt"),
        _file("transcript.txt"),
        _file("conversation.mp3", "audio/mpeg"),
        _file("NOTES.txt"),
    ]

    [whole] = _drive(_FakeHttp([_folder(), audio, *others])).lessons()
    [audio_only] = _drive(_FakeHttp([_folder(), audio])).lessons()

    assert whole.parts == frozenset(Part)
    assert audio_only.parts == {Part.AUDIO}


def test_lessons_should_gather_files_across_pages() -> None:
    """A folder's files are found even when Drive lists them on a later page.

    Missing one would make a finished lesson look due, and pay for it again.
    """
    http = _FakeHttp([_folder()], [_file("raw transcript.txt")])

    [lesson] = _drive(http).lessons()

    assert lesson.parts == {Part.RAW}


@pytest.mark.parametrize(
    ("files", "reason"),
    [
        ([_folder("Vocabulary"), _RECORDING], "no date in the folder name"),
        ([_folder("2026-13-45"), _RECORDING], "bad date in '2026-13-45'"),
        ([_folder(), _RECORDING, _file("extra.mp3", "audio/mpeg")], "more than one"),
        ([_folder(), _RECORDING, _CLIP], "more than one recording"),
    ],
)
def test_lesson_that_cannot_be_read_should_be_skipped_and_explained(
    files: list[dict[str, Any]], reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    """A folder that needs a person is reported, and doesn't stop the run.

    With two recordings, the wrong one would be transcribed and paid for.
    """
    with caplog.at_level(logging.WARNING):
        assert _drive(_FakeHttp(files)).lessons() == []

    assert reason in caplog.text


def test_homework_audio_should_not_hold_up_a_lesson_already_started() -> None:
    """Once something is made from the recording, other audio doesn't matter."""
    files = [_folder(), _RECORDING, _CLIP, _file("raw transcript.txt")]

    [lesson] = _drive(_FakeHttp(files)).lessons()

    assert lesson.parts == {Part.RAW}


@pytest.mark.parametrize("status", Status)
def test_lessons_should_read_their_status(status: Status) -> None:
    """The status decides what is worked on, whatever the notes say."""
    files = [_folder(), _RECORDING, _file("NOTES.txt"), _file("METADATA.txt")]
    http = _FakeHttp(files, content=f"date: 2026-12-16\nStatus:  {status} \n")

    [lesson] = _drive(http).lessons()

    assert lesson.status is status
    assert lesson.is_waiting is (status is Status.WAITING)


def test_lesson_without_metadata_should_be_waiting() -> None:
    """A new lesson needs only its recording, even with notes already in it."""
    [lesson] = _drive(_FakeHttp([_folder(), _RECORDING, _file("NOTES.txt")])).lessons()

    assert lesson.is_waiting


@pytest.mark.parametrize(
    "content",
    ["status: finished", "date: 2026-12-16", "", "status: waiting\nstatus: done"],
)
def test_lesson_with_a_status_it_cannot_read_should_be_skipped(
    content: str, caplog: pytest.LogCaptureFixture
) -> None:
    """A mistyped status is reported, never guessed: guessing could pay twice."""
    http = _FakeHttp([_folder(), _RECORDING, _file("METADATA.txt")], content=content)

    with caplog.at_level(logging.WARNING):
        assert _drive(http).lessons() == []

    assert "one status line, with one of: waiting, done" in caplog.text


@pytest.mark.parametrize("name", ["NOTES.txt", "METADATA.txt", "NOTES", "Metadata"])
def test_file_that_became_a_google_doc_should_be_skipped_and_explained(
    name: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Drive can't send a Doc as a file, so one would stop every lesson, not just this.

    A Doc may lose the ".txt", and must not be ignored for it.
    """
    doc = _file(name, "application/vnd.google-apps.document")

    with caplog.at_level(logging.WARNING):
        assert _drive(_FakeHttp([_folder(), _RECORDING, doc])).lessons() == []

    assert "is a Google Doc" in caplog.text


@pytest.mark.parametrize(
    "copy",
    [
        _file("notes.txt"),
        _file("NOTES", "application/vnd.google-apps.document"),
    ],
)
def test_second_copy_of_a_file_should_be_skipped_and_explained(
    copy: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Either could be the one that was edited, so neither is guessed at."""
    files = [_folder(), _RECORDING, _file("NOTES.txt"), copy]

    with caplog.at_level(logging.WARNING):
        assert _drive(_FakeHttp(files)).lessons() == []

    assert "more than one" in caplog.text


def test_set_status_should_write_the_metadata() -> None:
    """The first status makes the file, with the lesson's date in it."""
    http = _FakeHttp([_folder()])

    _drive(http).set_status(_LESSON, Status.DONE)

    assert http.metadata == {"name": "METADATA.txt", "parents": [_LESSON]}
    assert http.content.decode() == "date: 2026-12-16\nstatus: done\n"


@pytest.mark.parametrize("name", ["NOTES.txt", "METADATA.txt"])
def test_notes_and_status_should_replace_the_file_there(
    name: str, transcript: Path
) -> None:
    """Both change over a lesson's life, and a second copy would be ambiguous."""
    http = _FakeHttp([_folder(), _file(name)])

    if name == "NOTES.txt":
        _drive(http).save(_LESSON, Part.NOTES, transcript)
    else:
        _drive(http).set_status(_LESSON, Status.FAILED)

    assert http.method == "PATCH"
    assert http.url.endswith(f"/{name}")
    assert http.metadata == {}


def test_load_should_copy_a_part_to_disk(tmp_path: Path) -> None:
    """The recording is found under whatever name it arrived with."""
    path = tmp_path / "recording"
    http = _FakeHttp([_folder(), _file("audio.mp3", "audio/mpeg"), _RECORDING])

    _drive(http).load(_LESSON, Part.RECORDING, path)

    assert http.url.endswith(f"/{_RECORDING['id']}")
    assert path.read_bytes() == _CONTENT


def test_load_should_fail_when_the_file_is_damaged(tmp_path: Path) -> None:
    """A download cut short is an error, not a success."""
    raw = _file("raw transcript.txt", md5="wrong")

    with pytest.raises(OSError, match="does not match"):
        _drive(_FakeHttp([_folder(), raw])).load(_LESSON, Part.RAW, tmp_path / "raw")


@pytest.fixture
def transcript(tmp_path: Path) -> Path:
    path = tmp_path / "clean.txt"
    path.write_text("نَعَمْ.", encoding="utf-8")
    return path


def test_save_should_put_a_part_in_the_lesson_folder(transcript: Path) -> None:
    """A transcript lands in its own lesson's folder with its text intact."""
    http = _FakeHttp([_folder()])

    _drive(http).save(_LESSON, Part.TRANSCRIPT, transcript)

    assert http.metadata == {"name": "transcript.txt", "parents": [_LESSON]}
    assert http.content.decode() == "نَعَمْ."


def test_save_should_not_make_a_second_copy(transcript: Path) -> None:
    """A part already in the folder is refused before anything is sent."""
    http = _FakeHttp([_folder(), _file("transcript.txt")])

    with pytest.raises(FileExistsError):
        _drive(http).save(_LESSON, Part.TRANSCRIPT, transcript)

    assert http.metadata == {}


def test_save_should_fail_when_the_copy_is_damaged(transcript: Path) -> None:
    """A saved file that differs from the local one is an error, not a success."""
    http = _FakeHttp([_folder()], md5="wrong")

    with pytest.raises(OSError, match="does not match"):
        _drive(http).save(_LESSON, Part.TRANSCRIPT, transcript)


def test_damaged_notes_should_never_be_deleted(transcript: Path) -> None:
    """They may hold the owner's own words, so the advice is to push again."""
    http = _FakeHttp([_folder(), _file("NOTES.txt")], md5="wrong")

    with pytest.raises(OSError, match="push it again"):
        _drive(http).save(_LESSON, Part.NOTES, transcript)
