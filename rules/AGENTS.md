# BookStory Plugin Rules

When working on any BookStory podcast editing task (sync, transcription, audio cleaning, cutting, graphics, archival inserts, trailer, thumbnail, or QA), always activate and follow the `bookstory-podcast-editor` skill (v3.6).

- Never apply face slimming or Beauty v2 (`bookstory_beauty_v2.py`) unless the user explicitly requests it — always ask first.
- Never delete an episode's `_render_tmp` folder before final 1080p delivery and loudness QA (`-16 LUFS`, `<= -2.0 dBTP`) are approved by the user.
- Always set `PYTHONUTF8=1` when invoking Python scripts over Vietnamese paths on Windows, and resolve tools/music via `BOOKSTORY_TOOLS_DIR` and `BOOKSTORY_MUSIC_DIR` instead of hardcoded user paths.
- Never overwrite hand-edited `BookStory_Tap{N}_Transcript.txt` files.
- Always pull brand colors, typography, and layout specs from `resources/brand_spec.json` via `bookstory_brand.py` / `bookstory_series.py`.
- Follow the mandatory review order: 10-minute 540p preview -> full 540p -> final 1080p master.
