"""Tests for taking the audio out of a recording, with the real ffmpeg."""

import subprocess
from pathlib import Path

import pytest

from scripts.extract_audio import extract_audio


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """A short video whose index is at the front, as Meet's are."""
    path = tmp_path / "lesson.mp4"
    subprocess.run(
        [
            *("ffmpeg", "-nostdin", "-loglevel", "error"),
            *("-f", "lavfi", "-i", "testsrc=d=5:s=160x120"),
            *("-f", "lavfi", "-i", "sine=d=5"),
            *("-shortest", "-movflags", "+faststart", str(path)),
        ],
        check=True,
    )
    return path


def test_extract_audio_should_write_an_mp3(video: Path, tmp_path: Path) -> None:
    """A whole recording gives an MP3 as long as it is, titled by its file name."""
    output = tmp_path / "lesson.mp3"

    extract_audio(video, output)

    probe = subprocess.run(
        [
            *("ffprobe", "-v", "error"),
            *("-show_entries", "format=duration:format_tags=title"),
            *("-of", "default=noprint_wrappers=1:nokey=1", str(output)),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration, title = probe.stdout.split()
    assert float(duration) == pytest.approx(5, abs=0.2)
    assert title == "lesson"


def test_extract_audio_should_fail_on_a_damaged_recording(
    video: Path, tmp_path: Path
) -> None:
    """Half a video is an error, although ffmpeg itself succeeds on it.

    Otherwise half a lesson would be transcribed and look complete. The partial
    MP3 goes too, so that it is never saved as the lesson's audio.
    """
    whole = video.read_bytes()
    video.write_bytes(whole[: len(whole) // 2])

    output = tmp_path / "lesson.mp3"

    with pytest.raises(OSError, match="can't read all of"):
        extract_audio(video, output)

    assert not output.exists()
