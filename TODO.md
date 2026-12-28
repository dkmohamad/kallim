# TODO

In-flight work on the kallim chunk set and pipeline. **Open** is live,
**Backlog** is decided-but-not-needed, **Done** is kept only for the reasoning
that stops a rejected option being re-proposed.

Behaviour that is true of the tool rather than pending belongs in `README.md`
and `DESIGN.md`, not here — what a deleted row leaves behind, how the
content-addressed cache decides what to regenerate, and what `kallim prune`
removes are all in README under *Output* and *Anki workflow*.

## Open

- **Put a real Google Meet lesson through the daily task.** One past lesson has been
  through every step. The only Meet recording tried was a short test, which stopped at
  its raw transcript.

- **Check whether Meet's recordings expire.** Google keeps them for three months by
  default. Whether moving one to the shared drive stops that is not known. The lesson's
  MP3 is a separate file, so only the video is at risk.

- **Add vocab to the daily task.** It stops at the conversation MP3. `distil-lesson`
  finds candidates in the teacher's corrections. The words the teacher types in the
  meeting chat are a second source, which nothing reads yet. To decide: whether Claude
  may fix candidates itself until `chunk-review` passes them.

- **Bring the past lessons in.** Their recordings are on David's computer or attached to
  their entries in the Notion Recordings database. Each needs a dated folder in the
  shared drive with its recording, and any vocab from its chat in a text file beside it.
  Copy the recordings, and leave the Notion entries as they are until David archives the
  database. The daily task then does one a day. Voicing one costs 8,000 to 9,000
  ElevenLabs credits.

- **Move new lessons into the shared drive automatically.** A Google automation is the
  idea, not yet tried. Go by `[Arabic lesson]` in the meeting's title, which Meet carries
  into the folder's name. Never look inside recordings, because other meetings are
  private. Meet makes the folder a few minutes before the recording arrives, so it must
  not be moved too early.

- **Move the remaining skills off Notion.** Lessons are kept in lesson storage
  (`LessonStorage` in [src/kallim/lesson.py](src/kallim/lesson.py)), and Notion is only for freeform
  notes. Three skills still depend on it, and the README describes them as they
  are, so each change updates both:
  - `distil-lesson` still finds past lessons in the Recordings database. A file
    path already works.
  - `shadow` publishes its transcript as a Notion page. It belongs beside its MP3.
  - `extract-vocab` finds lessons in the Recordings database, and reads the
    Scratchpad and its gap queue. A file path already works for a lesson.

  The Notion ids in `CLAUDE.local.md` go when the last of them does.

- **Gates that refuse a bad commit, as the shared policy promises.** The
  README now points contributors at `@casomoltd/tooling`'s public
  `docs/commit.md`, which says a commit that fails lint, breaks a test or
  carries a malformed message is refused. Here only `commit-msg` (commitlint)
  and `pre-push` (ruff, ruff format, pyright, pytest) run: there is no
  `pre-commit` hook, so a failing commit lands and is caught only at push, and
  there is no CI workflow as a backstop. Add `.husky/pre-commit` running the
  same uv suite as `pre-push`, and a `.github/workflows/ci.yml` that runs it on
  push. Also: `@casomoltd/tooling` is pinned at `^0.28.0` against 0.49.x
  upstream; bump it so `commitlint` uses the current house rules. Raised
  9 Nov 2026 from the workspace session that made the policy public.

- **Lazy-dispatch in `cli.py`.** `pydub` and `elevenlabs` are already fully
  deferred (`audio.py`, `cache.py`, `script.py` lazy-import them, `PLC0415`
  per-file-ignored for exactly that). What remains is `cli.py` importing every
  command module at the top, so any command transitively loads `genanki` via
  `generate_anki.py`: `kallim lint` ≈ 0.46 s against ≈ 0.03 s for the `lint`
  module alone. Moving each import into its dispatch branch wins ~0.35 s per
  invocation and costs a second per-file-ignore. Deferred to keep the
  lazy-import deviation list short.
- **Attach the source recording to an ingested batch**, so a chunk can be
  drilled *and* heard in the voice that said it. Per-chunk clips are the harder
  version and are not wanted yet: they need each vowelled chunk matched to the
  transcript's unvowelled words, whose timings `transcribe` receives but doesn't
  keep. That's new infrastructure rather than a refactor. Revisit only if the
  whole-file approach proves insufficient.
- **Incremental output and Drive sync.** Every `kallim generate` writes a new
  timestamped `output/` directory even when one section changed, and getting it
  onto a phone is a manual full-folder copy. Wanted: rebuild only the sections
  whose chunks changed, and sync with `rsync`/rclone so only changed files move.

## Backlog

- **More than two speakers in `kallim transcribe`.** It expects two at most, which suits
  lessons: without the limit it split one speaker in two. A podcast or video would need
  that to be adjustable.

- **The web player, parked on the `shadowing-player` branch.** A Next.js page
  that plays a lesson conversation with its lines in sync (line timings come
  from a VTT that the branch's `kallim script` also writes). It works and is
  tested, but reading the transcript while the audio plays covers the
  need with nothing to maintain. Revisit only if that stops being enough, for
  example when listening on the phone needs tap-to-replay a single line.

- **An `examples` field.** Ellipsis frames stay the drillable row, and the
  sentence a frame was lifted from rides along on the Anki card back. Settled
  during the 2026-09 history repointing and not built, so a frame and its parent
  sentence are currently two unrelated rows and the card gives the frame with no
  context. Needs a column on `Chunk`, a `lint` rule (an example must not itself
  be a row), and a card-template change.
- **`kallim export` / `apply-edits`.** Some rows were mined from
  corrected-ChatGPT MSA and read as stilted. Making them idiomatic is a
  qualitative judgement, better done interactively in claude.ai than by an agent
  here — so **do not build a "teacher review" skill**. The only friction worth
  tooling is the round-trip: `export --section <topic>` to a pasteable table,
  `apply-edits` to read back `id → new_arabic` and edit in place by id. Editing
  by id is safe because the Anki GUID is `genanki.guid_for(chunk.id)`, so a card
  updates rather than orphaning, and the cache regenerates only the changed side.
  Never Fuṣḥā-fy Egyptian. Build it only if the manual round-trip proves
  annoying, which is a thing to find out rather than assume.
- **An optional era tag.** All Arab/Islamic history sits under one `history`
  topic. Splitting it per era was built and removed as unnecessary: it made every
  row carry a syllabus judgement, and nothing needs to drill one era apart from
  another. If that changes, reach for an *optional* second label, empty for most
  rows — not a required column or a re-tag of the bank.
- **Hash the full synthesis parameter set into the cache key.** The key is
  `content_hash(voice + text)` and nothing else — not the model, not the output
  format, not any voice setting, and not even the voice *id* (it hashes the
  register or speaker *name*, so swapping `ELEVENLABS_VOICE_MSA` in `.env`
  changes nothing); why that matters is in DESIGN under *Speech rate*.

  The fix is to include everything that determines the audio — model id, output
  format, resolved voice id and any voice settings — in the hashed string.

  **Do it with a re-key migration, not a re-render.** A naive change invalidates
  all 2,454 cached clips and costs roughly **75,000 credits** to rebuild both
  banks. Instead compute each row's new key under the *current* parameters and
  rename the existing file to it: the bytes are already correct, only the name
  is wrong. That is exactly how the 83 teacher clips were re-keyed when the
  speaker key moved from a name to a role — 83 renames, zero credits.

  Worth doing before any synthesis parameter is added, not after. Adding `speed`
  first and the key second means paying for the rebuild twice.
- **Images on word cards.** Decomposing sentences leaves plain vocabulary, a
  word used many ways with no sentence to hold it. An image beside the word, on
  top of the existing audio, gives it something to stick to: a card for smoking
  shows someone smoking, and a family photo is the best image when one fits.
  Personal photos live outside this repo, which is public. Needs an optional
  image reference on `Chunk`, the media file bundled like audio in
  `generate_anki.py`, and a card-template slot. Wanted; not started.

## Done

- **Reclassified, re-tagged and thinned the chunk set.** `concept_tag` became
  `topic`; the two-value `tag` that briefly joined it was removed again.
  `DESIGN.md` has the live schema.
- **Removed the synthetic scene pipeline** rather than tuning it — the generated
  conversations sounded unnatural, and the answer was real lesson material, not
  better prompts.
- **Ingested the text half of authentic chunks** — 101 from three MSA lesson
  transcripts (`47f4316`), without per-chunk audio.
- **Content-addressed the audio cache and added `kallim prune`**, superseding
  the two options on the table: a file named by the hash of its own text is
  correct by construction, so neither a full fresh regen nor prune-orphans-only
  is needed. `prune` reads every bank, so freezing a register cannot make its
  audio look deletable. An `audio/manifest.json` design was written up here for
  months and never built.
