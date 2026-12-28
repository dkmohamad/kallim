"""Take the audio out of a lesson recording, as a small MP3.

A lesson's video is about forty times the size of its audio. The MP3 is what
gets transcribed, and what plays on a phone.
"""

import subprocess
from pathlib import Path

__all__ = ["extract_audio"]

# One channel at 48 kbit/s keeps speech clear at about 20 MB an hour.
_CHANNELS = "1"
_BITRATE = "48k"

# The end of ffmpeg's output, which is enough to say what is wrong.
_ERROR_CHARS = 500


def extract_audio(recording: Path, output: Path) -> None:
    """Write the recording's audio to an MP3, replacing one already there.

    Raises:
        OSError: If any of the recording can't be read. ffmpeg itself succeeds
            on a damaged file, so the partial MP3 is deleted.
    """
    done = subprocess.run(
        [
            *("ffmpeg", "-nostdin", "-y", "-loglevel", "error"),
            *("-i", str(recording)),
            *("-vn", "-ac", _CHANNELS, "-b:a", _BITRATE),
            # What a phone's player shows: in storage every lesson has the same name.
            *("-metadata", f"title={output.stem}"),
            str(output),
        ],
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    if done.returncode or done.stderr:
        reason = done.stderr.strip()[-_ERROR_CHARS:]
        output.unlink(missing_ok=True)
        raise OSError(f"ffmpeg can't read all of {recording}: {reason}")
