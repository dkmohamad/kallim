# The daily lesson task

A Claude Code scheduled task takes the oldest waiting lesson in the Arabic shared
drive's **Lessons** folder, transcribes it, cleans and translates the transcript,
voices it and puts everything back in the lesson's own folder. This is how to set it up
again from nothing.
What a lesson's folder holds, and how to have one done again, is in the
[README](README.md#what-do-you-want-to-do).

It runs on a temporary computer at Anthropic, from a fresh copy of this repo's
`main`. A change to the code or the skills takes effect once it is pushed.

Use a Google Workspace account, for Meet's recording and the shared drive.

## Google Meet

In the lesson's Calendar event, open **Video call options** before the lesson starts:

- Under **Meeting records**, tick **Record the meeting**. Recording starts by itself once
  you join from a computer.
- Turn **continuous meeting chat** off, so that the lesson's chat is saved with it.

Meet makes a folder for the meeting, named after it with the date, and puts the
recording in it. Move that folder into **Lessons**, in the shared drive, once the
recording is there.

## Google Drive

1. Make a shared drive for the lessons. A service account can't own files, so an
   ordinary shared folder won't do. At the top of it make a folder called **Lessons**,
   the only place the task looks. `fetch` names any dated folder left at the top of the
   drive.
2. In a Google Cloud project, turn on the Drive API, then make a service account with
   no roles and a JSON key. Never put the key file in this repo, which is public.
3. Add the service account to the shared drive as **Contributor**. It can add and edit
   files but not delete them, and it can open nothing else in Drive.

## ElevenLabs

Make an API key restricted to **Speech to Text**, **Text to Speech** and **User**.
**User** lets `kallim speak` check the credits left before it spends any.

A voice from the ElevenLabs library can be withdrawn by its owner. If that happens the
run fails with `voice_access_denied` and the lesson stays waiting: choose another
voice, change its id in [config.py](src/kallim/config.py), and push it.

## The cloud environment

Connect GitHub on [claude.ai/code](https://claude.ai/code), and check that this repo is
in the menu under the message box, under **Repositories**. In the same menu, under
**Environments**, make one with:

- **Network access:** limited, with package managers on and three sites allowed:
  `api.elevenlabs.io`, `www.googleapis.com` and `oauth2.googleapis.com`.
- **Network secrets:** the service account's key, as a Google service account with the
  Drive scope, limited to `www.googleapis.com`; and the ElevenLabs key, in the header
  `xi-api-key` with no prefix, limited to `api.elevenlabs.io`. They are added to
  requests on the way out, so the task never sees them.
- **Variables:** `DRIVE_ID`, the shared drive's id; and `ELEVENLABS_API_KEY=placeholder`,
  because `transcribe` and `speak` stop without a value.
- **Setup script:**

  ```bash
  #!/bin/bash
  set -e
  if ! command -v ffmpeg; then
    apt-get update
    apt-get install -y ffmpeg
  fi
  ```

## The scheduled task

Make it at [claude.ai/code/routines](https://claude.ai/code/routines): daily at 6am UK
time, in that environment, with this repo and no connectors. It runs on Sonnet. Its
instructions are below. Change them here first, then paste them into the task, which
keeps its own copy.

> Process one Arabic lesson.
>
> 1. Run `uv run kallim fetch`. If nothing is waiting, report that and any `Skipped:` lines, and stop. It prints the lesson's folder and the full path to give each file. Use those paths exactly.
> 2. If it fetched the transcript, go to step 4. If it fetched the raw transcript, go to step 3. Otherwise run `uv run kallim transcribe <the fetched file> --output <the raw transcript>` once, in the background, keep all its output outside the lesson's folder, and wait for it to finish. Then run `uv run kallim push <the folder>`, so that it is never paid for twice.
> 3. If the raw transcript isn't an Arabic lesson, clean nothing and go to the paragraph on that below. Otherwise clean the raw transcript with the clean skill, into the transcript file `fetch` named, then put English under it with the translate skill. Then run `uv run kallim push <the folder>`. If it refuses the transcript, put right the line it names and run it again.
> 4. If `fetch` said the conversation is already in storage, go to step 5. Otherwise make `scratch/<date>.txt`, a copy of the transcript without its English lines, with `mkdir -p scratch` and then `LC_ALL=C.UTF-8 grep -vP '^[^\p{Arabic}\p{Latin}]*\p{Latin}' <the transcript> > scratch/<date>.txt`. Run `uv run kallim speak scratch/<date>.txt --render`, once, in the background, keeping its output outside the lesson's folder, and wait for it to finish. If it says that a line of the text is wrong, put that line right in the copy and run it again: a title, a date or a list of notes comes out of the copy. If it says that the voice refuses a line, don't reword it: the lesson has failed, as below. If it fails any other way, run it once more in this session, because the clips already made are reused. Then move `scratch/<date>-spoken.mp3` to the conversation path `fetch` named.
> 5. Add to the notes file anything that went wrong. If the file is there already, keep every word of it and add yours at the end. Then run `uv run kallim push <the folder> --status done`.
>
> If the lesson itself is the problem, move any transcript that clean and translate haven't both finished out of the lesson's folder into `scratch/`, because `push` can't save the notes or the status past it. Never patch one up to get it through. Then write why in the notes and push them with `--status failed`, or `--status "not a lesson"` if it isn't one, so that it isn't tried again every day. That covers a damaged recording, cleaning or translating that fails, and ElevenLabs refusing the lesson's own words. Do the same if `transcribe` fails after printing `Sending`, whatever the cause, because it may have been charged.
>
> If anything else fails for a reason that isn't the lesson's, such as no network, a missing program, a key without permission or too few credits, write no notes, move any unfinished clean transcript to `scratch/` in the same way, with its notes file, run `uv run kallim push <the folder>` with no status to save what was made, and report it. The lesson stays waiting and is tried again the next day. If `push` refuses a file, put right what it names and run it again. If it fails any other way, run it once more, then report it.
>
> Don't change, commit or push anything in the git repository: it is public, and transcripts are private. Finish by reporting what was done, how many lessons are still waiting, and anything that failed.

## When a run goes wrong

A run can show as succeeded when a step inside it failed, so read its report. A
problem with the lesson is also in the lesson's `NOTES.txt`, and closes it. Any other
problem leaves the lesson waiting for the next day.

Drive can take a couple of minutes to list a file that has just been moved, renamed or
saved, so a lesson moved in just before a run may wait until the next one.
