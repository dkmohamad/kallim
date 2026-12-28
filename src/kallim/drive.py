"""Lessons kept as folders in the Arabic shared drive.

Each lesson is one folder in the drive's ``Lessons`` folder, dated in its name, holding
the recording and everything made from it.

There is no login here: this runs in a Claude Code cloud environment, whose
proxy adds the Google login to each request. ``DRIVE_ID`` names the shared drive.
"""

import datetime
import hashlib
import logging
import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

from requests import Response, Session

from .lesson import Lesson, LessonId, Part, Status

__all__ = ["DriveStorage", "make_drive_storage"]

logger = logging.getLogger(__name__)

_FILES_URL = "https://www.googleapis.com/drive/v3/files"
_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
_FOLDER = "application/vnd.google-apps.folder"
_DOC = "application/vnd.google-apps.document"
_CHUNK_BYTES = 8 * 1024 * 1024
_TIMEOUT_SECONDS = 300
_ALL_DRIVES = {"supportsAllDrives": "true"}

# The folder at the top of the drive that every lesson's own folder goes in.
_HOME = "Lessons"

# Meet writes 2026/12/27 in a folder's name; one made by hand has 2026-12-27.
_DATE_RE = re.compile(r"(\d{4})[/-](\d{2})[/-](\d{2})")

# What each part is called. The recording is missing because it keeps whatever name
# it arrived with.
_NAMES = {
    Part.AUDIO: "audio.mp3",
    Part.RAW: "raw transcript.txt",
    Part.TRANSCRIPT: "transcript.txt",
    Part.CONVERSATION: "conversation.mp3",
    Part.NOTES: "NOTES.txt",
}

# Practice audio kept in a lesson's folder. It is never the recording.
_PRACTICE = "shadowing.mp3"

# The lesson's date and status, one "name: value" to a line.
_METADATA = "METADATA.txt"
_STATUS_RE = re.compile(r"^status:[ \t]*(.*?)\s*$", re.MULTILINE | re.IGNORECASE)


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
    def key(self) -> str:
        """The name to compare, the same for a text file and a Google Doc made of it."""
        name = self.name.casefold()
        if self.mime_type == _DOC:
            return name.removesuffix(".txt") + ".txt"
        return name

    @property
    def part(self) -> Part | None:
        """The part this is named as, if it is one kallim saves."""
        return next((p for p, n in _NAMES.items() if n.casefold() == self.key), None)

    @property
    def is_metadata(self) -> bool:
        """Whether this holds the lesson's status."""
        return self.key == _METADATA.casefold()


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

    @property
    def metadata(self) -> _File | None:
        """The file that holds the lesson's status, once it has one."""
        return next((file for file in self.files if file.is_metadata), None)

    def check(self) -> None:
        """Raise ValueError if one of kallim's files is there twice or is a Google Doc.

        Either comes from editing one by hand, and leaves no telling what it says.
        """
        ours = [file for file in self.files if file.part or file.is_metadata]
        keys = [file.key for file in ours]
        for file in ours:
            if keys.count(file.key) > 1:
                raise ValueError(f"more than one {file.name} in {self.name!r}")
            if file.mime_type == _DOC:
                raise ValueError(f"{file.name} in {self.name!r} is a Google Doc")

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

    def as_lesson(self, status: Status) -> Lesson:
        """The lesson this folder holds.

        Raises:
            ValueError: If it has no real date, or two recordings and nothing made
                from either, since the wrong one would be paid for.
        """
        lesson = Lesson(LessonId(self.id), self.date, frozenset(self.parts()), status)
        if len(self._recordings()) > 1 and not lesson.parts:
            raise ValueError(f"more than one recording in {self.name!r}")
        return lesson

    def _recordings(self) -> list[_File]:
        """Any audio or video that could be the lesson."""
        return [
            file
            for file in self.files
            if file.mime_type.startswith(("video/", "audio/"))
            and not file.part
            and file.key != _PRACTICE
        ]


class DriveStorage:
    """A ``LessonStorage`` in a Google shared drive."""

    def __init__(self, http: Session, drive_id: str) -> None:
        self._http = http
        self._drive_id = drive_id

    def lessons(self) -> list[Lesson]:
        """Every lesson in the ``Lessons`` folder.

        One that can't be read is logged and left out. So is a dated folder at the
        top of the drive: it is probably a lesson nobody moved.

        Raises:
            FileNotFoundError: If the drive has no ``Lessons`` folder.
            ValueError: If it has more than one.
        """
        files = list(self._files())
        for file in _folders_in(self._drive_id, files):
            if _DATE_RE.search(file.name):
                logger.warning("Skipped: %r is not in the %s folder", file.name, _HOME)
        found: list[Lesson] = []
        for folder in self._folders(files):
            try:
                folder.check()
                found.append(folder.as_lesson(self._status(folder)))
            except ValueError as error:
                logger.warning("Skipped: %s", error)
        return found

    def load(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Download a part, and check that it arrived whole."""
        folder = self._folder(lesson_id)
        file = folder.parts().get(part)
        if file is None:
            raise LookupError(f"no {part} in {folder.name!r}")
        with self._open(file) as reply, path.open("wb") as handle:
            for chunk in reply.iter_content(_CHUNK_BYTES):
                handle.write(chunk)
        with path.open("rb") as handle:
            copied = hashlib.file_digest(handle, "md5").hexdigest()
        if copied != file.md5:
            raise OSError(f"{path} does not match {file.name}: download it again")

    def save(self, lesson_id: LessonId, part: Part, path: Path) -> None:
        """Upload a part under its proper name, and check that it arrived whole."""
        folder = self._folder(lesson_id)
        old = folder.parts().get(part)
        if old and part is not Part.NOTES:
            raise FileExistsError(f"{folder.name} already has {old.name}")
        self._upload(folder, _NAMES[part], path.read_bytes(), old)

    def set_status(self, lesson_id: LessonId, status: Status) -> None:
        """Write the lesson's metadata file, replacing the one there."""
        folder = self._folder(lesson_id)
        text = f"date: {folder.date}\nstatus: {status}\n"
        self._upload(folder, _METADATA, text.encode(), folder.metadata)

    def _status(self, folder: _Folder) -> Status:
        """The status in the folder's metadata (ValueError if there isn't just one)."""
        if folder.metadata is None:
            return Status.WAITING
        with self._open(folder.metadata) as reply:
            found = _STATUS_RE.findall(reply.content.decode("utf-8-sig"))
        try:
            [status] = found
            return Status(status.lower())
        except ValueError:
            known = ", ".join(Status)
            raise ValueError(
                f"{folder.name!r} needs one status line, with one of: {known}"
            ) from None

    def _open(self, file: _File) -> Response:
        reply = self._http.get(
            f"{_FILES_URL}/{file.id}",
            params={**_ALL_DRIVES, "alt": "media"},
            stream=True,
            timeout=_TIMEOUT_SECONDS,
        )
        reply.raise_for_status()
        return reply

    def _upload(
        self, folder: _Folder, name: str, content: bytes, old: _File | None
    ) -> None:
        start = self._http.request(
            "PATCH" if old else "POST",
            f"{_UPLOAD_URL}/{old.id}" if old else _UPLOAD_URL,
            params={
                **_ALL_DRIVES,
                "uploadType": "resumable",
                "fields": "md5Checksum",
            },
            json={} if old else {"name": name, "parents": [folder.id]},
            timeout=_TIMEOUT_SECONDS,
        )
        start.raise_for_status()
        done = self._http.put(
            start.headers["Location"], data=content, timeout=_TIMEOUT_SECONDS
        )
        done.raise_for_status()
        if done.json()["md5Checksum"] != hashlib.md5(content).hexdigest():
            # Never the notes, which may be the owner's own words.
            keep = old and name != _METADATA
            remedy = "push it again" if keep else "delete it from Drive, then push"
            raise OSError(f"{name} does not match its copy: {remedy}")

    def _folder(self, lesson_id: LessonId) -> _Folder:
        for folder in self._folders(list(self._files())):
            if folder.id == lesson_id:
                return folder
        raise LookupError(f"no lesson folder {lesson_id} in {_HOME}")

    def _folders(self, files: Sequence[_File]) -> list[_Folder]:
        """Each folder in ``Lessons``, with what it holds."""
        homes = [
            file
            for file in _folders_in(self._drive_id, files)
            if file.name.casefold() == _HOME.casefold()
        ]
        if not homes:
            raise FileNotFoundError(f"no {_HOME} folder at the top of the shared drive")
        if len(homes) > 1:
            raise ValueError(f"more than one {_HOME} folder in the shared drive")
        return [
            _Folder(file.id, file.name, tuple(f for f in files if file.id in f.parents))
            for file in _folders_in(homes[0].id, files)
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


def _folders_in(parent_id: str, files: Iterable[_File]) -> list[_File]:
    return [f for f in files if f.mime_type == _FOLDER and parent_id in f.parents]


def make_drive_storage() -> DriveStorage:
    """The lessons in the drive named by DRIVE_ID (KeyError if unset)."""
    return DriveStorage(Session(), os.environ["DRIVE_ID"])
