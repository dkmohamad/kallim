"""Lessons kept as folders in the Arabic shared drive.

Each lesson is one folder, dated in its name, holding the recording and
everything made from it.

There is no login here: this runs in a Claude Code cloud environment, whose
proxy adds the Google login to each request. ``DRIVE_ID`` names the shared drive.
"""

import datetime
import hashlib
import logging
import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

from requests import Session

from .lesson import Lesson, LessonId, Part
from .model import DamagedError

__all__ = ["DriveStorage", "make_drive_storage"]

logger = logging.getLogger(__name__)

_FILES_URL = "https://www.googleapis.com/drive/v3/files"
_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
_FOLDER = "application/vnd.google-apps.folder"
_CHUNK_BYTES = 8 * 1024 * 1024
_TIMEOUT_SECONDS = 300
_ALL_DRIVES = {"supportsAllDrives": "true"}

# Meet writes 2026/12/27 in a folder's name; one made by hand has 2026-12-27.
_DATE_RE = re.compile(r"(\d{4})[/-](\d{2})[/-](\d{2})")

# A part kallim saved: a date, then the part's name.
_SAVED_RE = re.compile(r"\d{4}-\d{2}-\d{2} (.+)")

# What each part is called after its lesson's date. The recording is missing
# because it keeps whatever name it arrived with.
_NAMES = {
    Part.AUDIO: "audio.mp3",
    Part.RAW: "raw transcript.txt",
    Part.TRANSCRIPT: "transcript.txt",
    Part.PROBLEM: "PROBLEM.txt",
}


@dataclass(frozen=True, slots=True)
class _File:
    """A file or folder, as Drive describes it."""

    id: str
    name: str
    mime_type: str
    parents: tuple[str, ...]
    md5: str | None

    @classmethod
    def from_api(cls, item: Mapping[str, Any]) -> Self:
        return cls(
            id=item["id"],
            name=item["name"],
            mime_type=item["mimeType"],
            parents=tuple(item.get("parents", ())),
            md5=item.get("md5Checksum"),
        )

    @property
    def part(self) -> Part | None:
        """The part kallim saved this as, whatever date it was saved under.

        A folder's date can be corrected later, and what was already made and
        paid for still counts.
        """
        saved = _SAVED_RE.fullmatch(self.name)
        if saved is None:
            return None
        return next((part for part, name in _NAMES.items() if name == saved[1]), None)


@dataclass(frozen=True, slots=True)
class _Folder:
    """One lesson's folder and the files in it."""

    id: str
    name: str
    files: tuple[_File, ...]

    @property
    def date(self) -> datetime.date:
        """The date in the folder's name (ValueError if it has no real one)."""
        found = _DATE_RE.search(self.name)
        if found is None:
            raise ValueError(f"no date in the folder name {self.name!r}")
        try:
            return datetime.date(*map(int, found.groups()))
        except ValueError as error:
            raise ValueError(f"bad date in {self.name!r}: {error}") from None

    def name_of(self, part: Part) -> str:
        """What a part made by kallim is called in this folder."""
        return f"{self.date} {_NAMES[part]}"

    def parts(self) -> dict[Part, _File]:
        """The file for each part the folder holds.

        With more than one recording there is no telling which is the lesson, so
        none is given.
        """
        parts = {part: file for file in self.files if (part := file.part)}
        recordings = self._recordings()
        if len(recordings) == 1:
            parts[Part.RECORDING] = recordings[0]
        return parts

    def as_lesson(self) -> Lesson:
        """The lesson this folder holds.

        Raises:
            ValueError: If it has no real date, or two recordings and nothing made
                from either, since the wrong one would be paid for.
        """
        lesson = Lesson(LessonId(self.id), self.date, frozenset(self.parts()))
        if len(self._recordings()) > 1 and not lesson.parts:
            raise ValueError(f"more than one recording in {self.name!r}")
        return lesson

    def _recordings(self) -> list[_File]:
        """Any audio or video that isn't the MP3 kallim made."""
        return [
            file
            for file in self.files
            if file.mime_type.startswith(("video/", "audio/")) and not file.part
        ]


class DriveStorage:
    """A ``LessonStorage`` in a Google shared drive."""

    def __init__(self, http: Session, drive_id: str) -> None:
        self._http = http
        self._drive_id = drive_id

    def lessons(self) -> list[Lesson]:
        """Every lesson folder at the top of the drive.

        One that can't be read is logged and left out.
        """
        found: list[Lesson] = []
        for folder in self._folders():
            try:
                found.append(folder.as_lesson())
            except ValueError as error:
                logger.warning("Skipped: %s", error)
        return found

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Download a part, and check that it arrived whole."""
        folder = self._folder(lesson_id)
        file = folder.parts().get(part)
        if file is None:
            raise LookupError(f"no {part} in {folder.name!r}")
        with self._http.get(
            f"{_FILES_URL}/{file.id}",
            params={**_ALL_DRIVES, "alt": "media"},
            stream=True,
            timeout=_TIMEOUT_SECONDS,
        ) as reply:
            reply.raise_for_status()
            with path.open("wb") as handle:
                for chunk in reply.iter_content(_CHUNK_BYTES):
                    handle.write(chunk)
        _check_whole(path, file.md5, f"download {file.name} again")

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Upload a part under its proper name, and check that it arrived whole."""
        folder = self._folder(lesson_id)
        name = folder.name_of(part)
        if part in folder.parts():
            raise FileExistsError(f"{folder.name} already has {name}")
        start = self._http.post(
            _UPLOAD_URL,
            params={
                **_ALL_DRIVES,
                "uploadType": "resumable",
                "fields": "md5Checksum",
            },
            json={"name": name, "parents": [lesson_id]},
            timeout=_TIMEOUT_SECONDS,
        )
        start.raise_for_status()
        done = self._http.put(
            start.headers["Location"], data=path.read_bytes(), timeout=_TIMEOUT_SECONDS
        )
        done.raise_for_status()
        _check_whole(path, done.json()["md5Checksum"], f"delete {name} from Drive")

    def _folder(self, lesson_id: LessonId) -> _Folder:
        for folder in self._folders():
            if folder.id == lesson_id:
                return folder
        raise LookupError(f"no lesson folder {lesson_id} in the shared drive")

    def _folders(self) -> list[_Folder]:
        files = list(self._files())
        return [
            _Folder(file.id, file.name, tuple(f for f in files if file.id in f.parents))
            for file in files
            if file.mime_type == _FOLDER and self._drive_id in file.parents
        ]

    def _files(self) -> Iterator[_File]:
        params = {
            **_ALL_DRIVES,
            "includeItemsFromAllDrives": "true",
            "corpora": "drive",
            "driveId": self._drive_id,
            "q": "trashed = false",
            "pageSize": "1000",
            "fields": "nextPageToken,files(id,name,mimeType,parents,md5Checksum)",
        }
        while True:
            reply = self._http.get(_FILES_URL, params=params, timeout=_TIMEOUT_SECONDS)
            reply.raise_for_status()
            page = reply.json()
            yield from map(_File.from_api, page["files"])
            if "nextPageToken" not in page:
                return
            params["pageToken"] = page["nextPageToken"]


def make_drive_storage() -> DriveStorage:
    """The lessons in the drive named by DRIVE_ID (KeyError if unset)."""
    return DriveStorage(Session(), os.environ["DRIVE_ID"])


def _check_whole(path: Path, expected: str | None, remedy: str) -> None:
    with path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "md5").hexdigest()
    if actual != expected:
        raise DamagedError(f"{path} does not match its copy in Drive: {remedy}")
